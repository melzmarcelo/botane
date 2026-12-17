"use client";

/**
 * Estoque ▸ Transferências ▸ Nova: VÁRIOS produtos para UM destino, de uma vez.
 * (Nasceu em Ajustes; em 03/12/2026 o dono pediu as transferências direto no menu, e ela veio para cá.)
 *
 * 🔑 Pedido do dono (02/12/2026): "hoje estamos fazendo item por item, podemos fazer de uma quantidade maior; quando
 * colocamos o produto, já mostrar onde ele está disponível, e não listar todos os locais; e selecionar o local de
 * destino uma vez, pois todos vão para o mesmo local." Usa o mesmo envio das Tarefas (`POST /tarefas/transferir`):
 * entra tudo ou nada, a mesma chave no toque duplo, e para outra loja vira remessa (uma por local de origem).
 *
 * 🔴 **De onde sai nunca é adivinhado** (a regra de 169): com saldo num local só, ele vem escolhido; com mais de um,
 * a linha pergunta, e a lista mostra SÓ onde o produto tem saldo, com quanto tem. Sem saldo em lugar nenhum, aí sim
 * vêm os locais da loja, com o aviso. O que a linha mostra é o que vai no envio.
 */

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import BuscaCadastro from "@/components/busca-cadastro";
import { Aviso, Campo, Carregando, Cartao, Confirmacao } from "@/components/ui";
import { fonteProdutos, type ItemBusca } from "@/lib/busca-cadastro";
import { type Local } from "@/lib/cadastros";
import { plural, qtd, textoParaNumero } from "@/lib/numeros";
import { imprimirRemessa, locaisParaTransferir, ondeTemSaldo, transferirEmLote } from "@/lib/transferencias-estoque";
import { novaChave } from "@/lib/vales-emissao";

type OndeTem = { id_local: number; local: string; quantidade: number };
type Item = {
  /** A linha (o mesmo produto pode sair de dois locais: duas linhas). */
  linha: number;
  id_produto: number; nome: string; um: string;
  /** Os locais que a linha oferece: onde tem saldo (ou os da loja, se não tem em lugar nenhum). */
  opcoes: OndeTem[];
  semSaldo: boolean;
  /** "" = ainda não escolhido. */
  origem: string;
  quantidade: string;
  /** 232 (melhoria #8): item FORA DO CADASTRO — vai pelo nome, sem baixa na origem; só para outra loja. */
  livre?: boolean;
};

const PRODUTOS = fonteProdutos("controla_estoque=true", { comInativos: true });

export default function TransferenciaEmLote({ aoLancar }: { aoLancar: () => void }) {
  const router = useRouter();
  const aviso = useAviso();
  const [locais, setLocais] = useState<Local[] | null>(null);
  const [locaisTodos, setLocaisTodos] = useState<Local[]>([]);
  const [erroLocais, setErroLocais] = useState("");
  useEffect(() => {
    locaisParaTransferir()
      .then(({ daLoja, todos }) => { setLocais(daLoja); setLocaisTodos(todos); })
      .catch((e) => setErroLocais(e instanceof Error ? e.message : "Falha ao carregar os locais"));
  }, []);
  /** Este local é de outra loja que não a atual? Só então o nome dela importa. */
  const outraLoja = useCallback((l: Local) =>
    !!l.loja && !!locais?.length && l.id_unidade !== locais[0]?.id_unidade, [locais]);
  const [destino, setDestino] = useState("");
  const [itens, setItens] = useState<Item[]>([]);
  const [observacao, setObservacao] = useState("");
  const [buscando, setBuscando] = useState(false);
  const [incluidos, setIncluidos] = useState(0);
  const proxima = useRef(1);
  const [confirmando, setConfirmando] = useState(false);
  const [enviando, setEnviando] = useState(false);
  // 🔑 A mesma chave até dar certo: tentar de novo (rede, toque duplo) não transfere duas vezes.
  const [chave, setChave] = useState(novaChave);
  // 🔑 182 (03/12/2026, pedido do dono): primeiro O TIPO — interna (padrão: escolhe o local desta loja) ou para
  // uma filial (sem local: quem aponta é a filial, no recebimento). Antes a matriz escolhia o local da filial.
  const [tipo, setTipo] = useState("interna");
  const idLojaAtual = locais?.[0]?.id_unidade;
  const filiais = useMemo(() => {
    const vistas = new Map<number, string>();
    for (const l of locaisTodos) {
      if (l.id_unidade !== idLojaAtual && !vistas.has(l.id_unidade)) vistas.set(l.id_unidade, l.loja ?? `Loja ${l.id_unidade}`);
    }
    return [...vistas].map(([id, nome]) => ({ id, nome }));
  }, [locaisTodos, idLojaAtual]);
  const idLojaDestino = tipo.startsWith("loja:") ? Number(tipo.slice(5)) : null;
  const destinos = locais ?? [];
  const idDestino = idLojaDestino ? null : (Number(destino) || null);

  /** 232: mais uma linha de item fora do cadastro (o `id_produto` negativo só a distingue das outras). */
  function incluirLivre() {
    const linha = proxima.current++;
    const principal = locais?.[0];
    setItens((l) => [...l, {
      linha, id_produto: -linha, nome: "", um: "UN", semSaldo: false, livre: true, quantidade: "",
      opcoes: principal ? [{ id_local: principal.id, local: principal.nome, quantidade: 0 }] : [],
      origem: principal ? String(principal.id) : "" }]);
  }

  const n = (i: Item) => textoParaNumero(i.quantidade) ?? 0;
  const tem = (i: Item) => Number(i.opcoes.find((o) => String(o.id_local) === i.origem)?.quantidade ?? 0);
  const mudar = (alvo: Item, d: Partial<Item>) => setItens((l) => l.map((i) => (i === alvo ? { ...i, ...d } : i)));

  /** Trocar o destino: a linha que saía DELE perde a origem (e a pergunta volta), em vez de mandar para si mesmo. */
  function trocarDestino(v: string) {
    setDestino(v);
    setItens((l) => l.map((i) => (i.origem === v ? { ...i, origem: "" } : i)));
  }

  /**
   * 🔑 (02/12/2026, dono: "pode liberar o mesmo produto de dois locais") Cada linha do mesmo produto sai de um
   * local diferente: a linha só oferece os locais que as OUTRAS linhas dele ainda não usam.
   */
  const livres = (lista: Item[], i: Pick<Item, "id_produto" | "opcoes">, fora?: number) => {
    const usados = new Set(lista.filter((x) => x.id_produto === i.id_produto && x.linha !== fora && x.origem)
      .map((x) => x.origem));
    return i.opcoes.filter((o) => o.id_local !== idDestino && !usados.has(String(o.id_local)));
  };

  /** Mais uma linha do mesmo produto; com um local livre só, ele já vem escolhido. */
  function acrescentar(base: Omit<Item, "linha" | "origem" | "quantidade">) {
    const sobra = livres(itens, base);
    if (!sobra.length) {
      aviso.erro(`${base.nome} já está saindo de todos os locais onde tem saldo. Mude a quantidade.`);
      return;
    }
    const linha = proxima.current++;
    setItens((l) => [...l, { ...base, linha, quantidade: "",
      // Um local livre só (com saldo, e que não é o destino): vem escolhido. Fora isso, pergunta.
      origem: !base.semSaldo && sobra.length === 1 ? String(sobra[0].id_local) : "" }]);
  }

  async function incluir(p: ItemBusca | null) {
    if (!p) return;
    setIncluidos((x) => x + 1);
    const existente = itens.find((i) => i.id_produto === p.id);
    if (existente) {
      // Já está na lista: a busca de novo é "mais um local" (a lista de onde tem já veio com a primeira linha).
      acrescentar(existente);
      return;
    }
    setBuscando(true);
    try {
      acrescentar(await baseDe(p));
    } finally {
      setBuscando(false);
    }
  }

  /** O produto com os locais onde tem saldo (a linha só nasce depois de saber: nada para escolher às cegas). */
  async function baseDe(p: ItemBusca): Promise<Omit<Item, "linha" | "origem" | "quantidade">> {
    let com: OndeTem[] = [];
    try {
      // A rota do cadastro diz onde está e quanto tem, sem custo (169): serve a quem só transfere.
      com = (await ondeTemSaldo(p.id)).filter((l) => Number(l.quantidade) > 0);
    } catch {
      com = []; // sem a resposta, cai para os locais da loja, com a pergunta
    }
    const semSaldo = !com.length;
    const opcoes = semSaldo ? (locais ?? []).map((l) => ({ id_local: l.id, local: l.nome, quantidade: 0 })) : com;
    return { id_produto: p.id, nome: p.nome, um: String(p.bruto?.um_estoque ?? ""), opcoes, semSaldo };
  }

  /**
   * 🔑 (03/12/2026, dono: "na busca de produto pode colocar uma multisseleção") A janela da lupa ganha caixinhas e
   * devolve vários de uma vez; cada um vira uma linha, na ordem em que veio. O que já está na lista aparece marcado
   * e não se soma de novo (para tirar de outro local, é o "+ tirar também de outro local" da linha).
   */
  async function incluirVarios(escolhidos: ItemBusca[]) {
    const novos = escolhidos.filter((p) => !itens.some((i) => i.id_produto === p.id));
    if (!novos.length) return;
    setIncluidos((x) => x + 1);
    setBuscando(true);
    try {
      const bases = await Promise.all(novos.map(baseDe));
      bases.forEach((b) => acrescentar(b));
    } finally {
      setBuscando(false);
    }
  }

  const faltaOrigem = itens.some((i) => !i.origem);
  const faltaNome = itens.some((i) => i.livre && !i.nome.trim());
  const faltaQtd = itens.some((i) => n(i) <= 0);
  const vaiFicarNegativo = itens.filter((i) => !i.livre && i.origem && n(i) > tem(i));
  const temDestino = !!idDestino || !!idLojaDestino;
  const pronto = temDestino && itens.length > 0 && !faltaOrigem && !faltaQtd && !faltaNome;
  const nomeDestino = useMemo(() => {
    if (idLojaDestino) {
      const f = filiais.find((x) => x.id === idLojaDestino);
      return `${f?.nome ?? "a filial"} (o local, a filial escolhe ao receber)`;
    }
    const d = destinos.find((l) => l.id === idDestino);
    return d ? `${d.nome}${outraLoja(d) ? ` · ${d.loja}` : ""}` : "";
  }, [destinos, idDestino, idLojaDestino, filiais, outraLoja]);

  async function transferir() {
    setConfirmando(false);
    setEnviando(true);
    try {
      const r = await transferirEmLote({
        chave, ...(idLojaDestino ? { id_unidade_destino: idLojaDestino } : { id_local_destino: idDestino! }),
        observacao: observacao.trim() || null,
        itens: itens.map((i) => (i.livre
          ? { descricao_livre: i.nome.trim(), um_livre: i.um.trim() || null, id_local_origem: Number(i.origem), quantidade: n(i) }
          : { id_produto: i.id_produto, id_local_origem: Number(i.origem), quantidade: n(i) })),
      });
      // 🔑 (03/12/2026) A remessa sai com a opção de IMPRIMIR: a folha vai junto para a filial conferir pelo número.
      // (04/12/2026) No padrão do sistema: o PDF com o timbre da casa, numa aba (o toque do aviso libera a aba).
      aviso.sucesso(r.message, r.remessas?.length
        ? { texto: r.remessas.length === 1 ? "imprimir a remessa" : "ver as remessas",
            ao: () => (r.remessas!.length === 1
              ? void imprimirRemessa(r.remessas![0])
              : router.push("/estoque/solicitacoes?aba=REMESSAS")) }
        : undefined);
      // A lista e a chave recomeçam (quem chamou decide para onde ir: a página volta para a lista).
      setItens([]);
      setObservacao("");
      setChave(novaChave());
      aoLancar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível transferir");
    } finally {
      setEnviando(false);
    }
  }

  if (erroLocais) return <Aviso tipo="erro">{erroLocais}</Aviso>;
  if (!locais) return <Cartao><Carregando /></Cartao>;
  // ⚠️ Conta os locais das OUTRAS lojas também: a loja com um local só manda para a outra.
  if (Math.max(locais.length, locaisTodos.length) < 2) {
    return <Aviso tipo="info">Para transferir é preciso ter mais de um local de estoque (Cadastros ▸ Locais).</Aviso>;
  }

  return (
    <Cartao titulo="Produtos que vão">
      <div className="flex flex-col gap-4" id="transferencia-lote">
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="flex flex-col gap-4">
            {!!filiais.length && (
              <Campo rotulo="Transferência" dica={idLojaDestino ? "A filial escolhe o local ao receber." : "Entre locais desta loja."}>
                <select className="campo" id="transf-tipo" value={tipo}
                        onChange={(e) => {
                          setTipo(e.target.value);
                          setDestino("");
                          // 232: item fora do cadastro só vai para outra loja (aqui dentro não há o que mover).
                          if (!e.target.value.startsWith("loja:")) setItens((l) => l.filter((i) => !i.livre));
                        }}>
                  <option value="interna">Interna (nesta loja)</option>
                  {filiais.map((f) => <option key={f.id} value={`loja:${f.id}`}>Para {f.nome}</option>)}
                </select>
              </Campo>
            )}
            {!idLojaDestino && (
              <Campo rotulo="Para qual local" dica="Todos os produtos vão para ele.">
                <select className="campo" id="transf-destino" value={destino} onChange={(e) => trocarDestino(e.target.value)}>
                  <option value="">— escolha —</option>
                  {destinos.map((l) => <option key={l.id} value={l.id}>{l.nome}</option>)}
                </select>
              </Campo>
            )}
          </div>
          <Campo rotulo={itens.length ? "Mais produtos" : "Produtos"}
                 dica="código ou nome, e Tab; ou na lupa, marque vários de uma vez">
            {/* A busca recomeça vazia depois de cada produto (o `key` novo), com o cursor nela: é o próximo. */}
            <BuscaCadastro key={incluidos} fonte={PRODUTOS} selecionado={null} autoFocus={incluidos > 0}
                           aoEscolher={(i) => void incluir(i)}
                           aoEscolherVarios={(l) => void incluirVarios(l)}
                           jaEscolhidos={[...new Set(itens.filter((i) => !i.livre).map((i) => i.id_produto))]} />
            {/* 232 (melhoria #8, pedido do dono): o que ainda não está no cadastro vai pelo nome, sem baixa aqui. */}
            {idLojaDestino && (
              <button type="button" className="link-acao mt-1.5 text-[13px]" id="transf-incluir-livre"
                      onClick={incluirLivre}>+ item fora do cadastro</button>
            )}
          </Campo>
        </div>
        {buscando && <p className="text-[13.5px] text-suave">Vendo onde o produto está…</p>}

        {!!itens.length && (
          <ul className="flex flex-col divide-y divide-linha rounded border border-linha" id="transf-itens">
            {itens.map((i) => {
              const opcoes = livres(itens, i, i.linha);
              const pergunta = !i.origem;
              // Ainda há local com saldo que nenhuma linha deste produto usa: dá para tirar de mais um.
              const outroLocal = !i.semSaldo && !!i.origem && livres(itens, i).length > 0;
              if (i.livre) return (
                <li key={i.linha} data-item-livre={i.linha}
                    className="grid items-start gap-3 p-3 sm:grid-cols-[minmax(0,1.3fr)_minmax(0,1.3fr)_minmax(0,1fr)_auto]">
                  <label className="min-w-0">
                    <span className="text-[12.5px] text-suave">Item fora do cadastro</span>
                    <input className={`campo mt-0.5 ${i.nome.trim() ? "" : "border-alerta"}`} maxLength={160}
                           data-livre-nome={i.linha} placeholder="o nome do item" value={i.nome} autoFocus
                           onChange={(e) => mudar(i, { nome: e.target.value })} />
                  </label>
                  <p className="min-w-0 pt-5 text-[12.5px] leading-snug text-suave">
                    Sai sem baixa no estoque daqui. Quem recebe diz qual produto é (ou recebe só o registro).
                  </p>
                  <div className="min-w-0">
                    <span className="text-[12.5px] text-suave">Quantidade e unidade</span>
                    <div className="mt-0.5 flex gap-1.5">
                      <input className="campo mono min-w-0" inputMode="decimal" data-livre-qtd={i.linha}
                             value={i.quantidade} onChange={(e) => mudar(i, { quantidade: e.target.value })} />
                      <input className="campo w-16 shrink-0" maxLength={20} aria-label="unidade" value={i.um}
                             onChange={(e) => mudar(i, { um: e.target.value })} />
                    </div>
                  </div>
                  <button type="button" className="link-acao link-acao-erro justify-self-start sm:self-center sm:justify-self-auto"
                          aria-label={`Tirar ${i.nome || "item fora do cadastro"}`}
                          onClick={() => setItens((l) => l.filter((x) => x !== i))}>tirar</button>
                </li>
              );
              return (
                <li key={i.linha} data-item={i.id_produto} data-linha={i.linha}
                    className="grid items-start gap-3 p-3 sm:grid-cols-[minmax(0,1.3fr)_minmax(0,1.3fr)_minmax(0,1fr)_auto]">
                  <div className="min-w-0 pt-1">
                    <p className="font-semibold leading-tight">{i.nome}</p>
                    {i.semSaldo && <p className="mt-0.5 text-[12.5px] text-alerta">sem saldo em nenhum local: diga de onde sai</p>}
                    {outroLocal && (
                      <button type="button" className="link-acao mt-1.5 text-[12.5px]" data-outro-local={i.linha}
                              onClick={() => acrescentar(i)}>+ tirar também de outro local</button>
                    )}
                  </div>
                  <label className="min-w-0">
                    <span className="text-[12.5px] text-suave">Sai de</span>
                    {/* 🔴 Só onde TEM saldo, com quanto tem; com mais de um, vem em branco e pergunta. */}
                    <select className={`campo mt-0.5 ${pergunta ? "border-alerta" : ""}`} data-origem={i.id_produto}
                            value={opcoes.some((o) => String(o.id_local) === i.origem) ? i.origem : ""}
                            onChange={(e) => mudar(i, { origem: e.target.value })}>
                      <option value="">{opcoes.length > 1 ? `— está em ${opcoes.length} locais, escolha —` : "— escolha —"}</option>
                      {opcoes.map((o) => (
                        <option key={o.id_local} value={o.id_local}>
                          {o.local}{i.semSaldo ? "" : ` — ${qtd(o.quantidade)} ${i.um}`}
                        </option>
                      ))}
                    </select>
                  </label>
                  <div className="min-w-0">
                    <span className="text-[12.5px] text-suave">Quantidade{i.um ? ` (${i.um})` : ""}</span>
                    <div className="mt-0.5 flex gap-1.5">
                      <input className="campo mono min-w-0" inputMode="decimal" data-qtd={i.id_produto} value={i.quantidade}
                             onChange={(e) => mudar(i, { quantidade: e.target.value })} />
                      {tem(i) > 0 && (
                        <button type="button" className="btn btn-secundario btn-pequeno shrink-0" data-tudo={i.id_produto}
                                title="Levar tudo o que tem neste local"
                                // ⚠️ O número exato, e não o formatado: `qtd` arredonda para a tela.
                                onClick={() => mudar(i, { quantidade: String(tem(i)).replace(".", ",") })}>tudo</button>
                      )}
                    </div>
                    {i.origem && n(i) > tem(i) && (
                      <p className="mt-0.5 text-[12.5px] text-alerta">mais do que o sistema tem ali ({qtd(tem(i))})</p>
                    )}
                  </div>
                  <button type="button" className="link-acao link-acao-erro justify-self-start sm:self-center sm:justify-self-auto" aria-label={`Tirar ${i.nome}`}
                          onClick={() => setItens((l) => l.filter((x) => x !== i))}>tirar</button>
                </li>
              );
            })}
          </ul>
        )}

        <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
          <Campo rotulo="Observação" dica="vale para todos os produtos">
            <input className="campo" id="transf-observacao" value={observacao} maxLength={240} placeholder="o que aconteceu"
                   onChange={(e) => setObservacao(e.target.value)} />
          </Campo>
          <button type="button" className="btn btn-primario" id="transf-enviar" disabled={!pronto || enviando}
                  aria-busy={enviando} onClick={() => setConfirmando(true)}>
            {enviando ? "Transferindo…"
              : !itens.length ? "Inclua os produtos"
                : !temDestino ? "Escolha para onde vai"
                  : faltaNome ? "Falta o nome do item fora do cadastro"
                  : faltaOrigem ? "Falta dizer de onde sai"
                    : faltaQtd ? "Falta a quantidade"
                      : `Transferir ${plural(itens.length, "item", "itens")}`}
          </button>
        </div>
      </div>

      {confirmando && (
        <Confirmacao titulo="Transferir" rotuloConfirmar={`Transferir ${plural(itens.length, "item", "itens")}`}
                     ocupado={enviando} aoCancelar={() => setConfirmando(false)} aoConfirmar={() => void transferir()}>
          <p>Para <b>{nomeDestino}</b>:</p>
          <ul className="mt-2 flex flex-col divide-y divide-linha text-[14px]" id="transf-resumo">
            {itens.map((i) => (
              <li key={i.linha} className="flex justify-between gap-3 py-1.5">
                <span className="min-w-0">{i.nome} <span className="text-suave">{i.livre
                  ? "· fora do cadastro, sem baixa"
                  : `· sai de ${i.opcoes.find((o) => String(o.id_local) === i.origem)?.local}`}</span></span>
                <b className="mono shrink-0">{qtd(n(i))} {i.um}</b>
              </li>
            ))}
          </ul>
          {!!vaiFicarNegativo.length && (
            <p className="mt-3 text-[13.5px] text-alerta">
              O sistema tem menos do que sai de: {vaiFicarNegativo.map((i) => i.nome).join(", ")}. O saldo vai ficar
              negativo; confira o local e a quantidade.
            </p>
          )}
        </Confirmacao>
      )}
    </Cartao>
  );
}
