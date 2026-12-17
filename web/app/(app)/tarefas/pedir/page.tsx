"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Campo, Carregando } from "@/components/ui";
import { fonteProdutos } from "@/lib/busca-cadastro";
import { plural, qtd, textoParaNumero } from "@/lib/numeros";
import {
  FILTRO_COMPRADOS, type NovoItem, opcoesDoProduto, unidadesDeMedida, type Urgencia, URGENCIAS,
} from "@/lib/ordens-compra";
import { useSessao } from "@/lib/sessao";
import { enviarPedido, foraDoComum, opcoesDePedido, type SugestaoDePedido, useRascunho } from "@/lib/tarefas";

import { BotaoPrincipal, BuscaDeToque, ConfereQuantidade, Grupo, Opcao, Pronto, Quantidade, TelaTarefa } from "../pecas";

/**
 * Pedir compra: junta tudo o que falta, diz para quando e envia de uma vez (172).
 *
 * 🔑 Continua uma linha por item na ordem de compra. Com um pedido igual em aberto, a tela
 * mostra e a PESSOA decide se soma: nada é somado sozinho.
 */
type Item = {
  /** Identidade na tela: o item escrito não tem produto. */
  id: string;
  id_produto: number | null;
  nome: string;
  quantidade: string;
  um: string;
  unidades: string[];
  observacao: string;
  costume: number | null;
  costumeUm: string | null;
  /** O pedido aberto igual, na mesma situação de quem pede: só nele dá para somar. */
  abertos: { id: number; quantidade: number; um: string }[];
  somar: boolean;
};
type Rascunho = { itens: Item[]; urgencia: Urgencia };
const VAZIO: Rascunho = { itens: [], urgencia: "SEMANA" };
const ROTULO_URGENCIA: Record<Urgencia, string> = { HOJE: "Hoje", SEMANA: "Esta semana", PODE_ESPERAR: "Pode esperar" };

export default function PaginaPedir() {
  const aviso = useAviso();
  const { pode } = useSessao();
  const aprova = pode("compras.ordem_aprovar");
  const fonte = useMemo(() => fonteProdutos(FILTRO_COMPRADOS, { comInativos: true }), []);
  const [opcoes, setOpcoes] = useState<{
    frequentes: SugestaoDePedido[]; equipe: SugestaoDePedido[]; minimo: SugestaoDePedido[];
  } | null>(null);
  const [erro, setErro] = useState("");
  const [siglas, setSiglas] = useState<string[]>([]);
  const { dados, setDados, limpar, enviar } = useRascunho<Rascunho>("pedir", VAZIO);
  const { itens, urgencia } = dados;
  const [escrevendo, setEscrevendo] = useState<string | null>(null);
  const [conferidos, setConferidos] = useState<Set<string>>(new Set());
  const [ocupado, setOcupado] = useState(false);
  const [feito, setFeito] = useState("");

  useEffect(() => {
    opcoesDePedido().then(setOpcoes)
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar"));
    unidadesDeMedida().then((l) => setSiglas(l.map((u) => u.sigla))).catch(() => {});
  }, []);

  const mudar = (id: string, parte: Partial<Item>) =>
    setDados((d) => ({ ...d, itens: d.itens.map((i) => (i.id === id ? { ...i, ...parte } : i)) }));

  async function juntar(idProduto: number, nome: string, sugestao?: SugestaoDePedido) {
    if (itens.some((i) => i.id_produto === idProduto)) {
      aviso.erro(`${nome} já está na sua lista.`);
      return;
    }
    try {
      // ⚠️ Sempre perguntado na hora: o pedido em aberto pode ter nascido há um minuto.
      const o = await opcoesDoProduto(idProduto);
      const unidades = o.unidades.map((u) => u.um);
      const um = sugestao?.um && unidades.some((u) => u.toUpperCase() === sugestao.um!.toUpperCase())
        ? sugestao.um : (o.um_padrao ?? "");
      const minha = aprova ? "A_COMPRAR" : "AGUARDANDO";
      const novo: Item = {
        id: `p${idProduto}`, id_produto: idProduto, nome, um, unidades, observacao: "", somar: false,
        quantidade: sugestao?.sugerida ? String(sugestao.sugerida).replace(".", ",") : "1",
        costume: sugestao?.costume ?? null, costumeUm: sugestao?.costume ? um : null,
        abertos: o.abertos.filter((a) => a.status === minha)
          .map((a) => ({ id: a.id, quantidade: Number(a.quantidade), um: a.um })),
      };
      // ⚠️ Confere de novo: dois toques rápidos passariam os dois pela checagem de cima.
      setDados((d) => (d.itens.some((i) => i.id === novo.id) ? d : { ...d, itens: [...d.itens, novo] }));
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não deu para juntar o produto");
    }
  }

  function juntarEscrito() {
    const nome = (escrevendo ?? "").trim();
    if (!nome) return;
    const id = `t${nome.toLowerCase()}`;
    if (itens.some((i) => i.id === id)) {
      aviso.erro(`${nome} já está na sua lista.`);
      return;
    }
    setDados((d) => ({ ...d, itens: [...d.itens, {
      id, id_produto: null, nome, quantidade: "1", um: siglas.includes("UN") ? "UN" : "",
      unidades: [], observacao: "", costume: null, costumeUm: null, abertos: [], somar: false }] }));
    setEscrevendo(null);
  }

  const n = (i: Item) => textoParaNumero(i.quantidade) ?? 0;
  const aberto = (i: Item) => i.abertos.find((a) => a.um.toUpperCase() === i.um.toUpperCase());
  const demais = (i: Item) => i.um === i.costumeUm && foraDoComum(n(i), i.costume);
  const marca = (i: Item) => `${i.id}:${i.quantidade}:${i.um}`;
  const falta = itens.some((i) => n(i) <= 0 || !i.um) || itens.some((i) => demais(i) && !conferidos.has(marca(i)));

  async function pedir() {
    setOcupado(true);
    try {
      const corpo: NovoItem[] = itens.map((i) => ({
        ...(i.id_produto ? { id_produto: i.id_produto } : { descricao_livre: i.nome }),
        quantidade: n(i), um: i.um, urgencia, observacao: i.observacao.trim() || null,
        ...(i.somar && aberto(i) ? { somar_em: aberto(i)!.id } : {}),
      }));
      const r = await enviar((chave) => enviarPedido({ chave, itens: corpo }));
      setFeito(r.message);
      limpar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível pedir");
    } finally {
      setOcupado(false);
    }
  }

  if (feito) {
    return (
      <TelaTarefa titulo="Pedir compra">
        <Pronto mensagem={feito}>
          <Link href="/tarefas/pedidos" className="btn btn-primario min-h-[52px]">Ver meus pedidos</Link>
          <button type="button" className="btn btn-secundario min-h-[52px]" onClick={() => setFeito("")}>
            Pedir mais
          </button>
        </Pronto>
      </TelaTarefa>
    );
  }

  const naLista = new Set(itens.map((i) => i.id_produto));
  const sugestoes = (lista: SugestaoDePedido[], detalhe: (s: SugestaoDePedido) => string | undefined) =>
    lista.filter((s) => !naLista.has(s.id_produto)).slice(0, 8).map((s) => (
      <Opcao key={s.id_produto} data-sugerido={s.id_produto} titulo={s.nome} detalhe={detalhe(s)}
             direita={<span className="text-[24px] leading-none text-erva" aria-hidden>+</span>}
             onClick={() => void juntar(s.id_produto, s.nome, s)} />
    ));

  return (
    <TelaTarefa titulo="O que está faltando?" rodape={itens.length ? (
      <>
        <div className="grid grid-cols-3 gap-2" role="radiogroup" aria-label="Para quando?">
          {[...URGENCIAS].reverse().map((u) => (
            <button key={u.valor} type="button" role="radio" aria-checked={urgencia === u.valor}
                    data-urgencia={u.valor}
                    className={`btn px-2 text-[13.5px] ${urgencia === u.valor ? "btn-primario" : "btn-secundario"}`}
                    onClick={() => setDados((d) => ({ ...d, urgencia: u.valor }))}>
              {ROTULO_URGENCIA[u.valor]}
            </button>
          ))}
        </div>
        <BotaoPrincipal id="pedir-enviar" ocupado={ocupado} disabled={falta} onClick={() => void pedir()}>
          {falta ? "Confira as quantidades" : `Pedir ${plural(itens.length, "item", "itens")}`}
        </BotaoPrincipal>
      </>
    ) : undefined}>
      <Link href="/tarefas/pedidos" className="btn btn-secundario self-start" id="pedir-meus">Meus pedidos</Link>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      {itens.map((i) => {
        const igual = aberto(i);
        // ⚠️ Sem unidade cadastrada no produto, vale qualquer uma da casa (o mesmo da tela completa).
        const unidades = i.unidades.length ? i.unidades : siglas;
        return (
          <section key={i.id} className="cartao flex flex-col gap-3 p-4" data-pedido={i.id}>
            <div className="flex items-start justify-between gap-3">
              <p className="text-[16px] font-semibold leading-snug">{i.nome}</p>
              <button type="button" className="btn btn-terciario" aria-label={`Tirar ${i.nome}`}
                      onClick={() => setDados((d) => ({ ...d, itens: d.itens.filter((x) => x.id !== i.id) }))}>
                Tirar
              </button>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <Quantidade rotulo={`Quantidade de ${i.nome}`} valor={i.quantidade}
                          aoMudar={(quantidade) => mudar(i.id, { quantidade })} />
              {unidades.length === 1 ? <b className="text-[15px] text-suave">{i.um}</b> : (
                <div className="w-[110px]">
                  <select className="campo h-[52px]" aria-label={`Unidade de ${i.nome}`} value={i.um}
                          onChange={(e) => mudar(i.id, { um: e.target.value, somar: false })}>
                    {!i.um && <option value="">unidade</option>}
                    {unidades.map((u) => <option key={u} value={u}>{u}</option>)}
                  </select>
                </div>
              )}
            </div>
            {demais(i) && (
              <ConfereQuantidade texto={`O último pedido foi de ${qtd(i.costume)} ${i.costumeUm}.`}
                conferido={conferidos.has(marca(i))}
                aoConferir={(v) => setConferidos((c) => {
                  const novo = new Set(c);
                  if (v) novo.add(marca(i)); else novo.delete(marca(i));
                  return novo;
                })} />
            )}
            {igual && (
              <div className="flex flex-col gap-2" data-repetido={igual.id}>
                <p className="text-[14.5px] text-alerta">Já tem {qtd(igual.quantidade)} {igual.um} pedidos.</p>
                <div className="grid grid-cols-2 gap-2">
                  {([[true, "Somar neles"], [false, "Pedir à parte"]] as const).map(([v, rotulo]) => (
                    <button key={rotulo} type="button" aria-pressed={i.somar === v}
                            className={`btn ${i.somar === v ? "btn-primario" : "btn-secundario"}`}
                            onClick={() => mudar(i.id, { somar: v })}>{rotulo}</button>
                  ))}
                </div>
              </div>
            )}
            <input className="campo" maxLength={300} aria-label={`Observação de ${i.nome}`}
                   placeholder="Observação, se precisar" value={i.observacao}
                   onChange={(e) => mudar(i.id, { observacao: e.target.value })} />
          </section>
        );
      })}

      <BuscaDeToque id="pedir-busca" fonte={fonte} rotulo={itens.length ? "Mais alguma coisa?" : "Procurar"}
                    // O costume da pessoa vale também para o produto achado pela busca.
                    aoEscolher={(x) => void juntar(x.id, x.nome,
                      opcoes?.frequentes.find((s) => s.id_produto === x.id))} />
      {escrevendo === null ? (
        <button type="button" className="btn btn-secundario min-h-[52px]" id="pedir-escrever"
                onClick={() => setEscrevendo("")}>
          Não achei: escrever o nome
        </button>
      ) : (
        <section className="cartao flex flex-col gap-3 p-4">
          <Campo rotulo="O que precisa ser comprado?">
            <input id="pedir-nome" className="campo h-[52px]" autoFocus maxLength={160} value={escrevendo}
                   placeholder="Ex.: pano de prato" onChange={(e) => setEscrevendo(e.target.value)}
                   onKeyDown={(e) => e.key === "Enter" && juntarEscrito()} />
          </Campo>
          <div className="grid grid-cols-2 gap-2">
            <button type="button" className="btn btn-secundario" onClick={() => setEscrevendo(null)}>Cancelar</button>
            <button type="button" className="btn btn-primario" id="pedir-juntar" disabled={!escrevendo.trim()}
                    onClick={juntarEscrito}>Pôr na lista</button>
          </div>
        </section>
      )}

      {!opcoes ? (erro ? null : <Carregando />) : (
        <>
          {!!opcoes.frequentes.length && (
            <Grupo titulo="Você costuma pedir">{sugestoes(opcoes.frequentes, (s) => s.codigo ?? undefined)}</Grupo>
          )}
          {!!opcoes.equipe.length && (
            <Grupo titulo="A equipe costuma pedir">{sugestoes(opcoes.equipe, (s) => s.codigo ?? undefined)}</Grupo>
          )}
          {!!opcoes.minimo.length && (
            <Grupo titulo="Abaixo do mínimo">
              {sugestoes(opcoes.minimo, (s) => `tem ${qtd(s.saldo)} ${s.um_estoque ?? ""} · pedir ${qtd(s.sugerida)} ${s.um}`)}
            </Grupo>
          )}
        </>
      )}
    </TelaTarefa>
  );
}
