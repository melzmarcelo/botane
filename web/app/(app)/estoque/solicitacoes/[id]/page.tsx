"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import BuscaCadastro from "@/components/busca-cadastro";
import ExcluirDoProgramador from "@/components/excluir-do-programador";
import { Aviso, Campo, Carregando, Cartao, Confirmacao, Etiqueta } from "@/components/ui";
import { fonteProdutos, type ItemBusca } from "@/lib/busca-cadastro";
import { plural, qtd, textoParaNumero } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import {
  atenderSolicitacao, cancelarSolicitacao, excluirSolicitacao, obterSolicitacao, type OndeTem, SITUACAO, type Solicitacao,
} from "@/lib/solicitacoes";
import { ondeTemSaldo } from "@/lib/transferencias-estoque";
import { novaChave } from "@/lib/vales-emissao";

/**
 * Uma solicitação. Quem pediu acompanha; quem fornece MONTA A REMESSA aqui.
 *
 * 🔑 (03/12/2026, dono) A matriz manda o que vai: cada produto pedido vem com os locais onde tem saldo NA MATRIZ (um
 * só: já escolhido; mais de um: pergunta, nunca adivinhado), a quantidade pedida já preenchida, "não vai" para o que
 * fica, "+ tirar também de outro local" e "acrescentar produto" para o que não foi pedido. O que foi pedido e não vai
 * (ou vai a menos) vira a solicitação das pendências, sozinha.
 */
type Linha = {
  linha: number; id_produto: number; nome: string; um: string;
  /** Quanto foi pedido (nulo: a matriz acrescentou). Só a primeira linha do produto carrega. */
  pedido: number | null;
  opcoes: OndeTem[]; origem: string; quantidade: string; vai: boolean;
};
const PRODUTOS = fonteProdutos("controla_estoque=true", { comInativos: true });
const quando = (iso: string) =>
  new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit" });
const texto = (v: number) => String(v).replace(".", ",");

export default function PaginaSolicitacao() {
  const { id } = useParams<{ id: string }>();
  const aviso = useAviso();
  const { unidade: minhaLoja, pode } = useSessao();
  const [s, setS] = useState<Solicitacao | null>(null);
  const [erro, setErro] = useState("");
  const [linhas, setLinhas] = useState<Linha[]>([]);
  const [observacao, setObservacao] = useState("");
  const [incluidos, setIncluidos] = useState(0);
  const [confirmando, setConfirmando] = useState<"atender" | "cancelar" | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [chave, setChave] = useState(novaChave);
  const proxima = useRef(1);

  const carregar = useCallback(async () => {
    try {
      const r = await obterSolicitacao(Number(id));
      setS(r);
      setLinhas(r.itens.map((i) => ({
        linha: proxima.current++, id_produto: i.id_produto, nome: i.produto, um: i.um, pedido: i.quantidade,
        opcoes: i.onde_tem, origem: i.onde_tem.length === 1 ? String(i.onde_tem[0].id_local) : "",
        quantidade: texto(i.quantidade), vai: i.onde_tem.length > 0,
      })));
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, [id]);
  useEffect(() => {
    void carregar();
  }, [carregar]);

  if (erro) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!s) return <Cartao><Carregando /></Cartao>;

  const souFornecedora = s.id_unidade_fornecedora === minhaLoja;
  const souSolicitante = s.id_unidade_solicitante === minhaLoja;
  // 209: a solicitação antiga é só histórico — as abertas foram copiadas item a item para a tela nova, e montar a
  // remessa por aqui duplicaria. Atender agora é em Estoque ▸ Transferência ▸ Solicitação.
  const somenteHistorico: boolean = true;
  const montar = !somenteHistorico && s.status === "ABERTA" && souFornecedora && pode("estoque.transferencias");

  const n = (l: Linha) => textoParaNumero(l.quantidade) ?? 0;
  const tem = (l: Linha) => Number(l.opcoes.find((o) => String(o.id_local) === l.origem)?.quantidade ?? 0);
  const mudar = (alvo: Linha, d: Partial<Linha>) => setLinhas((a) => a.map((x) => (x === alvo ? { ...x, ...d } : x)));
  const livres = (l: Pick<Linha, "id_produto" | "opcoes">, fora?: number) => {
    const usados = new Set(linhas.filter((x) => x.id_produto === l.id_produto && x.linha !== fora && x.vai && x.origem)
      .map((x) => x.origem));
    return l.opcoes.filter((o) => !usados.has(String(o.id_local)));
  };
  function outroLocal(l: Linha) {
    const sobra = livres(l);
    setLinhas((a) => {
      const i = a.indexOf(l);
      const nova: Linha = { ...l, linha: proxima.current++, pedido: null, quantidade: "", vai: true,
                            origem: sobra.length === 1 ? String(sobra[0].id_local) : "" };
      return [...a.slice(0, i + 1), nova, ...a.slice(i + 1)];
    });
  }
  async function acrescentar(lista: ItemBusca[]) {
    setIncluidos((x) => x + 1);
    const novos = lista.filter((p) => !linhas.some((l) => l.id_produto === p.id));
    const bases = await Promise.all(novos.map(async (p) => {
      let opcoes: OndeTem[] = [];
      try {
        opcoes = (await ondeTemSaldo(p.id)).filter((o) => Number(o.quantidade) > 0);
      } catch { /* sem a resposta, a linha fica sem local e não deixa enviar */ }
      return { p, opcoes };
    }));
    setLinhas((a) => [...a, ...bases.map(({ p, opcoes }) => ({
      linha: proxima.current++, id_produto: p.id, nome: p.nome, um: String(p.bruto?.um_estoque ?? ""), pedido: null,
      opcoes, origem: opcoes.length === 1 ? String(opcoes[0].id_local) : "", quantidade: "", vai: opcoes.length > 0,
    }))]);
  }

  const vao = linhas.filter((l) => l.vai);
  const faltaOrigem = vao.some((l) => !l.origem);
  const faltaQtd = vao.some((l) => n(l) <= 0);
  // O que fica: por produto pedido, o pedido menos o que vai em todas as linhas dele.
  const pendentes = s.itens.map((i) => {
    const foi = vao.filter((l) => l.id_produto === i.id_produto).reduce((t, l) => t + n(l), 0);
    return { nome: i.produto, um: i.um, falta: Math.round((i.quantidade - foi) * 10000) / 10000 };
  }).filter((p) => p.falta > 0);
  const pronto = vao.length > 0 && !faltaOrigem && !faltaQtd;

  async function atender() {
    setConfirmando(null);
    setOcupado(true);
    try {
      const r = await atenderSolicitacao(s!.id, {
        chave, observacao: observacao.trim() || null,
        itens: vao.map((l) => ({ id_produto: l.id_produto, id_local_origem: Number(l.origem), quantidade: n(l) })),
      });
      aviso.sucesso(r.message);
      setChave(novaChave());
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível montar a remessa");
    } finally {
      setOcupado(false);
    }
  }
  async function cancelar() {
    setConfirmando(null);
    setOcupado(true);
    try {
      aviso.sucesso((await cancelarSolicitacao(s!.id)).message);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível cancelar");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="rotulo"><Link href="/estoque/solicitacoes" className="link-acao">Solicitações entre lojas</Link></p>
          <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">
            Solicitação #{s.id} <span className="align-middle text-[15px]"><Etiqueta cor={s.status === "ABERTA" ? "alerta" : s.status === "ATENDIDA" ? "erva" : "neutro"}>{SITUACAO[s.status]}</Etiqueta></span>
          </h1>
          <p className="mt-1 text-[14px] text-suave" id="sol-cabecalho">
            {s.loja_solicitante} pede para {s.loja_fornecedora} · vai para {s.local_destino} · {quando(s.criada_em)} por {s.criada_por}
            {s.id_solicitacao_origem && <> · pendências da <Link href={`/estoque/solicitacoes/${s.id_solicitacao_origem}`} className="link-acao">#{s.id_solicitacao_origem}</Link></>}
          </p>
          {s.observacao && <p className="mt-1 text-[14px]">Observação: {s.observacao}</p>}
        </div>
        {s.status === "ABERTA" && (souSolicitante || souFornecedora) && (
          <button type="button" className="btn btn-secundario" id="sol-cancelar" disabled={ocupado}
                  onClick={() => setConfirmando("cancelar")}>{souFornecedora && !souSolicitante ? "Recusar" : "Cancelar solicitação"}</button>
        )}
      </header>

      {s.status === "ATENDIDA" && (
        <Aviso tipo="ok">
          Atendida {s.atendida_em ? quando(s.atendida_em) : ""}{s.atendida_por ? ` por ${s.atendida_por}` : ""}.{" "}
          {s.id_transferencia && <Link href={`/transferencias/${s.id_transferencia}`} className="link-acao" id="sol-remessa">Ver a remessa #{s.id_transferencia}</Link>}
          {s.id_pendencias && <> · <Link href={`/estoque/solicitacoes/${s.id_pendencias}`} className="link-acao" id="sol-pendencias">o que ficou pendente: #{s.id_pendencias}</Link></>}
        </Aviso>
      )}
      {s.status === "ABERTA" && (
        <Aviso tipo="info">
          Esta solicitação é do modelo antigo: os itens dela já estão na lista nova, em{" "}
          <a href="/estoque/solicitacoes" className="link-acao">Solicitação entre lojas</a>. Atenda por lá.
        </Aviso>
      )}
      {!somenteHistorico && s.status === "ABERTA" && souSolicitante && !souFornecedora && (
        <Aviso tipo="info">Aguardando {s.loja_fornecedora} montar a remessa.</Aviso>
      )}
      {s.status === "ABERTA" && souFornecedora && !pode("estoque.transferencias") && (
        <Aviso tipo="info">Para montar a remessa é preciso a permissão de transferir.</Aviso>
      )}

      {!montar ? (
        <Cartao titulo="Produtos">
          <ul className="flex flex-col divide-y divide-linha text-[14px]" id="sol-itens-ver">
            {s.itens.map((i) => (
              <li key={i.id} className="flex flex-wrap justify-between gap-x-3 gap-y-0.5 py-2">
                <span className="min-w-0">{i.produto}</span>
                <span className="mono shrink-0">
                  {qtd(i.quantidade)} {i.um}
                  {i.qtd_atendida !== null && <span className="text-suave"> · foram {qtd(i.qtd_atendida)}</span>}
                </span>
              </li>
            ))}
          </ul>
        </Cartao>
      ) : (
        <Cartao titulo="Montar a remessa">
          <div className="flex flex-col gap-4">
            <ul className="flex flex-col divide-y divide-linha rounded border border-linha" id="sol-montar">
              {linhas.map((l) => {
                const opcoes = livres(l, l.linha);
                const maisUm = l.vai && !!l.origem && livres(l).length > 0;
                return (
                  <li key={l.linha} data-montar={l.id_produto} data-linha={l.linha}
                      className={`grid items-start gap-3 p-3 sm:grid-cols-[minmax(0,1.3fr)_minmax(0,1.3fr)_minmax(0,1fr)_auto] ${l.vai ? "" : "opacity-60"}`}>
                    <div className="min-w-0 pt-1">
                      <p className="font-semibold leading-tight">{l.nome}</p>
                      <p className="text-[12.5px] text-suave">
                        {l.pedido !== null ? `pediram ${qtd(l.pedido)} ${l.um}`
                          : s.itens.some((i) => i.id_produto === l.id_produto) ? "mais um local do mesmo produto"
                            : "acrescentado por aqui"}
                        {!l.opcoes.length && <span className="text-alerta"> · sem saldo nesta loja</span>}
                      </p>
                      {maisUm && (
                        <button type="button" className="link-acao mt-1 text-[12.5px]" data-outro-local={l.linha}
                                onClick={() => outroLocal(l)}>+ tirar também de outro local</button>
                      )}
                    </div>
                    {l.vai ? (
                      <>
                        <label className="min-w-0">
                          <span className="text-[12.5px] text-suave">Sai de</span>
                          <select className={`campo mt-0.5 ${!l.origem ? "border-alerta" : ""}`} data-montar-origem={l.linha}
                                  value={opcoes.some((o) => String(o.id_local) === l.origem) ? l.origem : ""}
                                  onChange={(e) => mudar(l, { origem: e.target.value })}>
                            <option value="">{opcoes.length > 1 ? `— está em ${opcoes.length} locais, escolha —` : "— escolha —"}</option>
                            {opcoes.map((o) => <option key={o.id_local} value={o.id_local}>{o.local} — {qtd(o.quantidade)} {l.um}</option>)}
                          </select>
                        </label>
                        <div className="min-w-0">
                          <span className="text-[12.5px] text-suave">Vai{l.um ? ` (${l.um})` : ""}</span>
                          <input className="campo mono mt-0.5 min-w-0" inputMode="decimal" data-montar-qtd={l.linha}
                                 value={l.quantidade} onChange={(e) => mudar(l, { quantidade: e.target.value })} />
                          {l.origem && n(l) > tem(l) && (
                            <p className="mt-0.5 text-[12.5px] text-alerta">mais do que o sistema tem ali ({qtd(tem(l))})</p>
                          )}
                        </div>
                      </>
                    ) : (
                      <p className="pt-1 text-[13.5px] text-suave sm:col-span-2">
                        {l.pedido !== null ? "não vai: fica pendente" : "não vai"}
                      </p>
                    )}
                    <button type="button" className="link-acao justify-self-start sm:self-center" data-nao-vai={l.linha}
                            disabled={!l.vai && !l.opcoes.length}
                            onClick={() => (l.pedido === null && l.vai
                              ? setLinhas((a) => a.filter((x) => x !== l))
                              : mudar(l, { vai: !l.vai }))}>
                      {l.vai ? (l.pedido === null ? "tirar" : "não vai") : "vai"}
                    </button>
                  </li>
                );
              })}
            </ul>

            <div className="grid gap-4 sm:grid-cols-2">
              <Campo rotulo="Acrescentar produto" dica="o que não foi pedido e vai junto; na lupa, marque vários">
                <BuscaCadastro key={incluidos} fonte={PRODUTOS} selecionado={null}
                               aoEscolher={(i) => i && void acrescentar([i])}
                               aoEscolherVarios={(l) => void acrescentar(l)}
                               jaEscolhidos={[...new Set(linhas.map((l) => l.id_produto))]} />
              </Campo>
              <Campo rotulo="Observação" dica="vai na remessa">
                <input className="campo" id="sol-obs-remessa" value={observacao} maxLength={500}
                       onChange={(e) => setObservacao(e.target.value)} />
              </Campo>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-[13.5px] text-suave" id="sol-pendentes">
                {pendentes.length
                  ? `${plural(pendentes.length, "item fica pendente", "itens ficam pendentes")}: vira uma solicitação nova.`
                  : "Vai tudo o que foi pedido."}
              </p>
              <button type="button" className="btn btn-primario" id="sol-atender" disabled={!pronto || ocupado}
                      onClick={() => setConfirmando("atender")}>
                {ocupado ? "Enviando…" : !vao.length ? "Nada vai" : faltaOrigem ? "Falta dizer de onde sai"
                  : faltaQtd ? "Falta a quantidade" : `Enviar remessa com ${plural(vao.length, "item", "itens")}`}
              </button>
            </div>
          </div>
        </Cartao>
      )}

      {confirmando === "atender" && (
        <Confirmacao titulo="Enviar a remessa" rotuloConfirmar="Enviar" ocupado={ocupado}
                     aoCancelar={() => setConfirmando(null)} aoConfirmar={() => void atender()}>
          <p>Para <b>{s.loja_solicitante} · {s.local_destino}</b>:</p>
          <ul className="mt-2 flex flex-col divide-y divide-linha text-[14px]" id="sol-resumo-remessa">
            {vao.map((l) => (
              <li key={l.linha} className="flex justify-between gap-3 py-1.5">
                <span className="min-w-0">{l.nome} <span className="text-suave">· sai de {l.opcoes.find((o) => String(o.id_local) === l.origem)?.local}</span></span>
                <b className="mono shrink-0">{qtd(n(l))} {l.um}</b>
              </li>
            ))}
          </ul>
          {!!pendentes.length && (
            <p className="mt-3 text-[13.5px]">
              Ficam pendentes (viram uma solicitação nova): {pendentes.map((p) => `${p.nome} (${qtd(p.falta)} ${p.um})`).join(", ")}.
            </p>
          )}
          <p className="mt-2 text-[13px] text-suave">O estoque só anda quando a outra loja receber e conferir.</p>
        </Confirmacao>
      )}
      <ExcluirDoProgramador id="sol-excluir" titulo="Excluir a solicitação" depois="/estoque/solicitacoes"
                            aoExcluir={() => excluirSolicitacao(s.id)}>
        <p>
          A solicitação #{s.id} e os itens dela são apagados. Solicitação não lança estoque.
          {s.id_transferencia ? <> A remessa nº {s.id_transferencia} que a atendeu fica: para tirá-la também, use o Excluir dela.</> : null}
        </p>
      </ExcluirDoProgramador>

      {confirmando === "cancelar" && (
        <Confirmacao titulo={souFornecedora && !souSolicitante ? "Recusar a solicitação" : "Cancelar a solicitação"}
                     rotuloConfirmar={souFornecedora && !souSolicitante ? "Recusar" : "Cancelar solicitação"} ocupado={ocupado}
                     aoCancelar={() => setConfirmando(null)} aoConfirmar={() => void cancelar()}>
          <p>Nada foi lançado no estoque. A solicitação fica na lista, como cancelada.</p>
        </Confirmacao>
      )}
    </div>
  );
}
