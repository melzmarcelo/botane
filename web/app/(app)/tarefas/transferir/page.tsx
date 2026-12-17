"use client";

import { useEffect, useMemo, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Modal } from "@/components/ui";
import { fonteProdutos } from "@/lib/busca-cadastro";
import { plural, qtd, textoParaNumero } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import {
  costumeDe, desfazerEnvio, type Destino, enviarTransferencia, foraDoComum, type LocalComSaldo, ondeTem, opcoesDeTransferencia,
  type ProdutoComSaldo, useRascunho,
} from "@/lib/tarefas";

import { BotaoPrincipal, BuscaDeToque, ConfereQuantidade, Grupo, Opcao, Pronto, Quantidade, TelaTarefa } from "../pecas";

/**
 * Transferir: escolhe o destino UMA vez, junta os produtos e envia tudo de uma vez (172).
 *
 * 🔴 **De onde sai nunca é adivinhado.** Com saldo num local só, ele vem escolhido; com mais de
 * um, a tela pergunta. É o erro que a etapa 1 corrigiu em Ajustes, e aqui a origem faz parte do
 * item: não existe valor guardado diferente do que está na tela.
 */
type Item = {
  id_produto: number; nome: string; um: string; quantidade: string;
  id_local: number; local: string; tem: number;
  /** ⚠️ Opcional: o rascunho guardado antes desta versão não tem. */
  costume?: number | null;
};
type Rascunho = { destino: Destino | null; itens: Item[] };
const VAZIO: Rascunho = { destino: null, itens: [] };
const PRODUTOS = fonteProdutos("controla_estoque=true", { comInativos: true });

export default function PaginaTransferir() {
  const aviso = useAviso();
  const { unidade } = useSessao();
  const [opcoes, setOpcoes] = useState<{ destinos: Destino[]; frequentes: ProdutoComSaldo[] } | null>(null);
  const [erro, setErro] = useState("");
  const { dados, setDados, limpar, enviar } = useRascunho<Rascunho>("transferir", VAZIO);
  const { destino, itens } = dados;
  const [todos, setTodos] = useState(false);
  const [perguntando, setPerguntando] = useState<{ produto: ProdutoComSaldo; semSaldo: boolean } | null>(null);
  const [conferindo, setConferindo] = useState(false);
  const [conferidos, setConferidos] = useState<Set<string>>(new Set());
  const [ocupado, setOcupado] = useState(false);
  const [feito, setFeito] = useState<{ id_envio: number; message: string } | null>(null);

  const carregar = () => opcoesDeTransferencia().then((o) => { setOpcoes(o); setErro(""); })
    .catch((x) => setErro(x instanceof Error ? x.message : "Falha ao carregar"));
  useEffect(() => { void carregar(); }, []);

  const daqui = useMemo(() => (opcoes?.destinos ?? []).filter((d) => d.id_unidade === unidade), [opcoes, unidade]);
  const deFora = useMemo(() => (opcoes?.destinos ?? []).filter((d) => d.id_unidade !== unidade), [opcoes, unidade]);

  const juntar = async (p: ProdutoComSaldo, l: LocalComSaldo) => {
    setPerguntando(null);
    if (itens.some((i) => i.id_produto === p.id_produto && i.id_local === l.id_local)) {
      aviso.erro(`${p.nome} saindo de ${l.local} já está na lista. Mude a quantidade dele.`);
      return;
    }
    const costume = await costumeDe("transferir", p.id_produto).catch(() => null);
    // ⚠️ Pela lista de AGORA: enquanto o costume era buscado, outro item pode ter entrado.
    setDados((d) => (d.itens.some((i) => i.id_produto === p.id_produto && i.id_local === l.id_local) ? d
      : { ...d, itens: [...d.itens, {
        id_produto: p.id_produto, nome: p.nome, um: p.um_estoque ?? "", quantidade: "",
        id_local: l.id_local, local: l.local, tem: Number(l.quantidade), costume }] }));
  };

  /** Pergunta ao servidor onde está AGORA: a lista dos mais usados pode ter alguns minutos. */
  async function escolher(p: Omit<ProdutoComSaldo, "locais">) {
    try {
      const com = (await ondeTem(p.id_produto))
        .filter((l) => Number(l.quantidade) > 0 && l.id_local !== destino?.id);
      const produto = { ...p, locais: com };
      if (com.length === 1) await juntar(produto, com[0]);
      else if (com.length > 1) setPerguntando({ produto, semSaldo: false });
      else {
        // Sem saldo é permitido (a entrada pode estar atrasada), mas a pessoa diz de onde sai.
        setPerguntando({ semSaldo: true, produto: { ...p, locais: daqui
          .filter((d) => d.id !== destino?.id)
          .map((d) => ({ id_local: d.id, local: d.nome, quantidade: 0 })) } });
      }
    } catch (x) {
      aviso.erro(x instanceof Error ? x.message : "Não deu para ver onde o produto está");
    }
  }

  const mudar = (alvo: Item, quantidade: string) =>
    setDados({ destino, itens: itens.map((i) => (i === alvo ? { ...i, quantidade } : i)) });
  const n = (i: Item) => textoParaNumero(i.quantidade) ?? 0;
  const demais = (i: Item) => foraDoComum(n(i), i.costume);
  const marca = (i: Item) => `${i.id_produto}:${i.id_local}:${i.quantidade}`;
  const semQuantidade = itens.some((i) => n(i) <= 0);
  const semConferir = itens.some((i) => demais(i) && !conferidos.has(marca(i)));
  const completo = itens.length > 0 && !semQuantidade && !semConferir;
  const semSaldo = itens.filter((i) => n(i) > i.tem);

  async function transferir() {
    if (!destino) return;
    setOcupado(true);
    try {
      const r = await enviar((chave) => enviarTransferencia({
        chave, id_local_destino: destino.id,
        itens: itens.map((i) => ({ id_produto: i.id_produto, id_local_origem: i.id_local, quantidade: n(i) })),
      }));
      setFeito(r);
      setConferindo(false);
      limpar();
      void carregar();
    } catch (x) {
      aviso.erro(x instanceof Error ? x.message : "Não foi possível transferir");
    } finally {
      setOcupado(false);
    }
  }

  if (feito) {
    return (
      <TelaTarefa titulo="Transferir">
        <Pronto mensagem={feito.message}>
          <button type="button" className="btn btn-primario min-h-[52px]" onClick={() => setFeito(null)}>
            Transferir mais
          </button>
          <button type="button" className="btn btn-terciario" id="tarefa-desfazer"
                  onClick={() => {
                    desfazerEnvio(feito.id_envio)
                      .then((r) => { aviso.sucesso(r.message); setFeito(null); void carregar(); })
                      .catch((x) => aviso.erro(x instanceof Error ? x.message : "Não foi possível desfazer"));
                  }}>
            Errei, desfazer
          </button>
        </Pronto>
      </TelaTarefa>
    );
  }

  if (!destino) {
    const escolherDestino = (d: Destino) =>
      // ⚠️ O que sairia do próprio destino sai da lista: não há para onde ir.
      setDados({ destino: d, itens: itens.filter((i) => i.id_local !== d.id) });
    const visiveis = todos ? daqui : daqui.slice(0, 6);
    return (
      <TelaTarefa titulo="Para onde vai?">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        {!opcoes ? (erro ? null : <Carregando />) : (
          <>
            <Grupo titulo="Nesta loja">
              {visiveis.map((d) => (
                <Opcao key={d.id} data-destino={d.id} titulo={d.nome} onClick={() => escolherDestino(d)} />
              ))}
              {daqui.length > visiveis.length && (
                <button type="button" className="btn btn-terciario self-start" id="transferir-todos"
                        onClick={() => setTodos(true)}>
                  Ver todos os {daqui.length} locais
                </button>
              )}
            </Grupo>
            {!!deFora.length && (
              <Grupo titulo="Outra loja">
                {deFora.map((d) => (
                  <Opcao key={d.id} data-destino={d.id} titulo={`${d.loja} · ${d.nome}`}
                         detalhe="Só entra lá quando alguém conferir" onClick={() => escolherDestino(d)} />
                ))}
              </Grupo>
            )}
          </>
        )}
      </TelaTarefa>
    );
  }

  const nomeDoDestino = destino.id_unidade === unidade ? destino.nome : `${destino.loja} · ${destino.nome}`;

  if (conferindo) {
    return (
      <TelaTarefa titulo="Está certo?" aoVoltar={() => setConferindo(false)} rodape={
        <BotaoPrincipal id="transferir-enviar" ocupado={ocupado} onClick={() => void transferir()}>
          {destino.id_unidade === unidade ? "Transferir" : "Enviar"} {plural(itens.length, "produto", "produtos")}
        </BotaoPrincipal>
      }>
        <p className="text-[16px]">Para <b>{nomeDoDestino}</b>:</p>
        <ul className="cartao divide-y divide-linha px-4" id="transferir-resumo">
          {itens.map((i) => (
            <li key={`${i.id_produto}:${i.id_local}`} className="flex items-center justify-between gap-3 py-3">
              <span className="min-w-0">
                <span className="block font-semibold">{i.nome}</span>
                <span className="block text-[13.5px] text-suave">sai de {i.local}</span>
              </span>
              <b className="mono shrink-0 text-[17px]">{qtd(n(i))} {i.um}</b>
            </li>
          ))}
        </ul>
        {!!semSaldo.length && (
          <Aviso tipo="info">
            O sistema tem menos do que você está tirando de: {semSaldo.map((i) => i.nome).join(", ")}.
            O saldo vai ficar <b>negativo</b>. Confira o local e a quantidade.
          </Aviso>
        )}
      </TelaTarefa>
    );
  }

  return (
    <TelaTarefa titulo="O que vai?"
                // ⚠️ Os produtos ficam: trocar só o destino não pode apagar a lista.
                aoVoltar={() => setDados({ destino: null, itens })}
                rodape={
      <BotaoPrincipal id="transferir-conferir" disabled={!completo} onClick={() => setConferindo(true)}>
        {semQuantidade ? "Falta dizer quanto vai" : semConferir ? "Confira as quantidades" : "Conferir"}
      </BotaoPrincipal>
    }>
      <p className="text-[16px]">Para <b>{nomeDoDestino}</b></p>
      {itens.map((i) => (
        <section key={`${i.id_produto}:${i.id_local}`} className="cartao flex flex-col gap-3 p-4"
                 data-item={i.id_produto} data-origem={i.id_local}>
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-[16px] font-semibold leading-snug">{i.nome}</p>
              <p className="text-[13.5px] text-suave">sai de <b className="text-tinta">{i.local}</b> · tem {qtd(i.tem)} {i.um}</p>
            </div>
            <button type="button" className="btn btn-terciario" aria-label={`Tirar ${i.nome}`}
                    onClick={() => setDados({ destino, itens: itens.filter((x) => x !== i) })}>
              Tirar
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <Quantidade rotulo={`Quantidade de ${i.nome}`} um={i.um} valor={i.quantidade}
                        aoMudar={(v) => mudar(i, v)} />
            {i.tem > 0 && (
              <button type="button" className="btn btn-secundario min-h-[52px]" data-tudo={i.id_produto}
                      // ⚠️ O número exato, e não o formatado: `qtd` arredonda para a tela.
                      onClick={() => mudar(i, String(i.tem).replace(".", ","))}>
                Tudo
              </button>
            )}
          </div>
          {n(i) > i.tem && <p className="text-[14px] text-alerta">É mais do que o sistema tem neste local.</p>}
          {demais(i) && (
            <ConfereQuantidade texto={`O costume é ${qtd(i.costume)} ${i.um}.`} conferido={conferidos.has(marca(i))}
              aoConferir={(v) => setConferidos((c) => {
                const novo = new Set(c);
                if (v) novo.add(marca(i)); else novo.delete(marca(i));
                return novo;
              })} />
          )}
        </section>
      ))}

      <BuscaDeToque id="transferir-busca" fonte={PRODUTOS} rotulo={itens.length ? "Mais algum produto?" : "Qual produto?"}
                    aoEscolher={(i) => void escolher({ id_produto: i.id, nome: i.nome, codigo: i.codigo,
                      um_estoque: (i.bruto?.um_estoque as string | null) ?? null })} />
      {!!opcoes?.frequentes.length && (
        <Grupo titulo="Costuma sair">
          {opcoes.frequentes.filter((p) => !itens.some((i) => i.id_produto === p.id_produto)).slice(0, 8).map((p) => (
            <Opcao key={p.id_produto} data-frequente={p.id_produto} titulo={p.nome}
                   detalhe={p.locais.slice(0, 2).map((l) => `${l.local}: ${qtd(l.quantidade)} ${p.um_estoque ?? ""}`).join(" · ")}
                   onClick={() => void escolher(p)} />
          ))}
        </Grupo>
      )}

      {perguntando && (
        <Modal titulo="De onde sai?" descricao={perguntando.produto.nome} largura="480px"
               aoFechar={() => setPerguntando(null)}>
          <div className="flex flex-col gap-2" id="transferir-origem">
            {perguntando.semSaldo && (
              <Aviso tipo="info">O sistema não tem saldo deste produto. Diga de onde ele está saindo.</Aviso>
            )}
            {perguntando.produto.locais.map((l) => (
              <Opcao key={l.id_local} data-local={l.id_local} titulo={l.local}
                     detalhe={perguntando.semSaldo ? undefined
                       : `tem ${qtd(l.quantidade)} ${perguntando.produto.um_estoque ?? ""}`}
                     onClick={() => void juntar(perguntando.produto, l)} />
            ))}
          </div>
        </Modal>
      )}
    </TelaTarefa>
  );
}
