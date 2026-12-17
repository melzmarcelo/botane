"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Campo, Carregando, Vazio } from "@/components/ui";
import { plural, qtd, textoParaNumero } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import {
  abrirRemessa, motivosDePerda, receberRemessa, type Remessa, type RemessaAberta, remessasAReceber,
} from "@/lib/tarefas";

import { BotaoPrincipal, Grupo, Opcao, Pronto, Quantidade, TelaTarefa } from "../pecas";

/**
 * Receber o que veio da outra loja (172): "Chegou tudo" num toque, e só quem tem falta conta.
 *
 * ⚠️ A regra é a da remessa (`transferencias.receber`): o que não chegou vira perda na loja de
 * origem. Receber duas vezes é recusado pelo servidor, então não precisa de chave de envio.
 */
export default function PaginaReceber() {
  const aviso = useAviso();
  const { unidade } = useSessao();
  const [lista, setLista] = useState<Remessa[] | null>(null);
  const [erro, setErro] = useState("");
  const [aberta, setAberta] = useState<RemessaAberta | null>(null);
  const [faltou, setFaltou] = useState(false);
  const [chegou, setChegou] = useState<Record<number, string>>({});
  const [motivos, setMotivos] = useState<{ id: number; nome: string }[]>([]);
  const [motivo, setMotivo] = useState("");
  const [obs, setObs] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [feito, setFeito] = useState("");

  const carregar = useCallback(async () => {
    try {
      setLista(await remessasAReceber(unidade));
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, [unidade]);
  useEffect(() => {
    void carregar();
    motivosDePerda().then(setMotivos).catch(() => {});
  }, [carregar]);

  async function abrir(id: number) {
    try {
      setAberta(await abrirRemessa(id));
      setFaltou(false);
      setChegou({});
      setMotivo("");
      setObs("");
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível abrir");
    }
  }

  if (feito) {
    return (
      <TelaTarefa titulo="Receber">
        <Pronto mensagem={feito}>
          <button type="button" className="btn btn-primario min-h-[52px]" onClick={() => setFeito("")}>
            Ver o que mais está chegando
          </button>
        </Pronto>
      </TelaTarefa>
    );
  }

  if (aberta) {
    const enviada = (i: RemessaAberta["itens"][number]) => Number(i.qtd_enviada);
    // ⚠️ Vazio é "não conferi ainda", e não zero: com "Faltou algo", cada item é respondido.
    const recebida = (i: RemessaAberta["itens"][number]) =>
      faltou ? textoParaNumero(chegou[i.id] ?? "") : enviada(i);
    const incompleto = aberta.itens.some((i) => recebida(i) === null);
    const aMais = aberta.itens.some((i) => (recebida(i) ?? 0) > enviada(i));
    // 232: o item fora do cadastro não vira perda (nada saiu da origem por ele).
    const temFalta = aberta.itens.some((i) => !i.fora_do_cadastro && (recebida(i) ?? enviada(i)) < enviada(i));
    const semProduto = aberta.itens.filter((i) => i.fora_do_cadastro && !i.id_produto);

    const receber = async () => {
      setOcupado(true);
      try {
        const r = await receberRemessa(aberta.id, {
          itens: aberta.itens.map((i) => ({ id_item: i.id, qtd_recebida: recebida(i),
            id_motivo_perda: motivo ? Number(motivo) : null,
            ...(i.fora_do_cadastro && !i.id_produto ? { sem_estoque: true } : {}) })),
          observacao: obs.trim() || null,
        });
        setFeito(r.message);
        setAberta(null);
      } catch (e) {
        aviso.erro(e instanceof Error ? e.message : "Não foi possível receber");
      } finally {
        // ⚠️ Relê sempre: sem resposta, a remessa pode já ter sido recebida.
        setOcupado(false);
        await carregar();
      }
    };

    return (
      <TelaTarefa titulo={`De ${aberta.loja_origem}`} aoVoltar={() => setAberta(null)} rodape={
        faltou ? (
          <>
            <BotaoPrincipal id="receber-enviar" ocupado={ocupado}
                            disabled={incompleto || aMais || (temFalta && !motivo)}
                            onClick={() => void receber()}>
              {incompleto ? "Diga quanto chegou de cada um" : temFalta ? "Receber com falta" : "Receber"}
            </BotaoPrincipal>
            <button type="button" className="btn btn-terciario" onClick={() => setFaltou(false)}>
              Não faltou nada
            </button>
          </>
        ) : (
          <>
            <BotaoPrincipal id="receber-tudo" ocupado={ocupado} onClick={() => void receber()}>
              Chegou tudo
            </BotaoPrincipal>
            <button type="button" className="btn btn-secundario min-h-[48px]" id="receber-faltou"
                    onClick={() => setFaltou(true)}>
              Faltou algo
            </button>
          </>
        )
      }>
        <p className="text-[15px] text-suave">Vai para <b className="text-tinta">{aberta.local_destino}</b>.</p>
        {/* 232 (melhoria #8): o produto se aponta na tela da remessa, antes de receber. */}
        {!!semProduto.length && (
          <Aviso tipo="info">
            {plural(semProduto.length, "item veio", "itens vieram")} fora do cadastro. Para entrar no estoque,{" "}
            <Link className="link-acao" href={`/transferencias/${aberta.id}`}>aponte o produto na remessa</Link>{" "}
            antes de receber; senão fica só o registro.
          </Aviso>
        )}
        <ul className="cartao divide-y divide-linha px-4">
          {aberta.itens.map((i) => (
            <li key={i.id} data-remessa-item={i.id} className="flex flex-col gap-2 py-3">
              <span className="flex items-center justify-between gap-3">
                <span className="font-semibold">{i.nome}</span>
                <b className="mono shrink-0">{qtd(i.qtd_enviada)} {i.um_estoque}</b>
              </span>
              {i.fora_do_cadastro && (
                <span className="text-[13.5px] text-alerta" data-fora-do-cadastro={i.id}>
                  fora do cadastro{i.id_produto ? " — entra como o produto apontado" : " — sem produto, entra só o registro"}
                </span>
              )}
              {faltou && (
                <>
                  <Quantidade rotulo={`Quanto chegou de ${i.nome}`} um={i.um_estoque}
                              valor={chegou[i.id] ?? ""} aoMudar={(v) => setChegou({ ...chegou, [i.id]: v })} />
                  {(recebida(i) ?? 0) > enviada(i) && (
                    <p className="text-[14px] text-erro">É mais do que foi enviado. Fale com a outra loja.</p>
                  )}
                </>
              )}
            </li>
          ))}
        </ul>
        {temFalta && (
          <>
            <Grupo titulo="Por que faltou?">
              {motivos.map((m) => (
                <Opcao key={m.id} titulo={m.nome} marcada={motivo === String(m.id)}
                       onClick={() => setMotivo(String(m.id))} />
              ))}
            </Grupo>
            <Aviso tipo="info">O que faltou vira perda em {aberta.loja_origem}.</Aviso>
          </>
        )}
        {faltou && (
          <Campo rotulo="Observação" opcional>
            <input className="campo h-[52px]" value={obs} maxLength={240} placeholder="Ex.: caixa amassada"
                   onChange={(e) => setObs(e.target.value)} />
          </Campo>
        )}
      </TelaTarefa>
    );
  }

  return (
    <TelaTarefa titulo="O que está chegando?">
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!lista ? (erro ? null : <Carregando />) : !lista.length ? (
        <Vazio>Nada chegando de outra loja agora.</Vazio>
      ) : lista.map((r) => (
        <Opcao key={r.id} data-remessa={r.id} titulo={`De ${r.loja_origem}`}
               detalhe={`${plural(r.itens, "produto", "produtos")} · para ${r.local_destino} · enviada ${
                 new Date(r.enviada_em).toLocaleString("pt-BR",
                   { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}`}
               onClick={() => void abrir(r.id)} />
      ))}
    </TelaTarefa>
  );
}
