"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Campo, Carregando, Vazio } from "@/components/ui";
import { urlArquivo } from "@/lib/api";
import { plural, qtd, textoParaNumero } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import {
  desfazerEnvio, enviarProducao, foraDoComum, type LinhaDaAgenda, type LocalComSaldo, type Medida,
  ondeTem, opcoesDeProducao, preverProducao, type Previsao, type Receita, useRascunho,
} from "@/lib/tarefas";
import { casaBusca } from "@/lib/texto";

import { BotaoPrincipal, ConfereQuantidade, Grupo, Opcao, Pronto, Quantidade, TelaTarefa } from "../pecas";

/**
 * Produzir em três passos: o que você fez, quanto, e pronto (172).
 *
 * 🔑 A quantidade é em RECEITAS, que é como a cozinha pensa, e a tela mostra quanto entra no
 * estoque ANTES de lançar. A conta vem do servidor, a mesma da produção.
 * 🔑 O que está na agenda abre na quantidade planejada, com o local e o modo planejados.
 */
type Escolha = {
  receita: Receita;
  agenda: LinhaDaAgenda | null;
  quantidade: string;
  medida: Medida;
  id_modo: number | null;
  id_local: number | null;
  observacao: string;
};

const RAPIDAS = [["0,5", "½"], ["1", "1"], ["2", "2"], ["3", "3"]] as const;
const naHora = (n: number | string) => String(Number(n)).replace(".", ",");

export default function PaginaProduzir() {
  const aviso = useAviso();
  const { pode } = useSessao();
  const [opcoes, setOpcoes] = useState<{ agenda: LinhaDaAgenda[]; receitas: Receita[] } | null>(null);
  const [erro, setErro] = useState("");
  const [busca, setBusca] = useState("");
  const { dados: e, setDados: setE, limpar, enviar } = useRascunho<Escolha | null>("produzir", null);
  const [outra, setOutra] = useState(false);
  const [mudar, setMudar] = useState(false);
  const [locais, setLocais] = useState<LocalComSaldo[]>([]);
  const [previsao, setPrevisao] = useState<Previsao | null>(null);
  const [erroPrevisao, setErroPrevisao] = useState("");
  const [conferido, setConferido] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const [feito, setFeito] = useState<{ id_envio: number; id_producao: number; message: string } | null>(null);

  const carregar = () => opcoesDeProducao().then((o) => { setOpcoes(o); setErro(""); })
    .catch((x) => setErro(x instanceof Error ? x.message : "Falha ao carregar"));
  useEffect(() => { void carregar(); }, []);

  const escolher = (receita: Receita, agenda: LinhaDaAgenda | null) => {
    setOutra(!!agenda);
    setMudar(false);
    setE({ receita, agenda, quantidade: agenda ? naHora(agenda.quantidade) : "1",
           medida: agenda ? "PORCOES" : "RECEITAS", id_modo: null, id_local: null, observacao: "" });
  };

  const idProduto = e?.receita.id_produto;
  useEffect(() => {
    setLocais([]);
    if (!idProduto) return;
    let vivo = true;
    ondeTem(idProduto).then((l) => vivo && setLocais(l)).catch(() => {});
    return () => { vivo = false; };
  }, [idProduto]);

  const n = e ? (textoParaNumero(e.quantidade) ?? 0) : 0;
  const local = e?.agenda ? e.agenda.id_local : e?.id_local;
  const modo = e?.agenda ? e.agenda.id_modo : e?.id_modo;
  const medida = e?.medida;
  useEffect(() => {
    // ⚠️ Some ANTES de perguntar: o botão nunca mostra a conta da quantidade anterior.
    setPrevisao(null);
    setErroPrevisao("");
    setConferido(false);
    if (!idProduto || !medida || n <= 0) return;
    let vivo = true;
    const t = setTimeout(() => {
      preverProducao({
        id_produto: String(idProduto), quantidade: String(n), medida,
        ...(local ? { id_local: String(local) } : {}),
        ...(modo ? { id_modo: String(modo) } : {}),
      }).then((p) => vivo && setPrevisao(p))
        .catch((x) => vivo && setErroPrevisao(x instanceof Error ? x.message : "Não deu para fazer a conta"));
    }, 300);
    return () => { vivo = false; clearTimeout(t); };
  }, [idProduto, medida, n, local, modo]);

  async function produzir() {
    if (!e) return;
    setOcupado(true);
    try {
      const r = await enviar((chave) => enviarProducao({
        chave, id_produto: e.receita.id_produto, quantidade: n, medida: e.medida,
        id_modo: e.agenda ? null : e.id_modo, id_local: e.agenda ? null : e.id_local,
        id_agenda: e.agenda?.id ?? null, observacao: e.agenda ? null : e.observacao.trim() || null,
      }));
      setFeito(r);
      limpar();
      void carregar();
    } catch (x) {
      aviso.erro(x instanceof Error ? x.message : "Não foi possível produzir");
    } finally {
      setOcupado(false);
    }
  }

  if (feito) {
    return (
      <TelaTarefa titulo="Produzir">
        <Pronto mensagem={feito.message}>
          {pode("etiquetas.imprimir") && (
            <Link href={`/etiquetas?producao=${feito.id_producao}`} className="btn btn-primario min-h-[52px]">
              Imprimir etiquetas
            </Link>
          )}
          <button type="button" className="btn btn-secundario min-h-[52px]" onClick={() => setFeito(null)}>
            Produzir outra coisa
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

  if (e) {
    const um = previsao?.um_estoque ?? e.receita.um_estoque ?? "";
    const faltando = previsao?.itens.filter((i) => i.falta > 0) ?? [];
    const demais = !!previsao && foraDoComum(previsao.quantidade, e.receita.costume);
    const modos = e.agenda ? [] : (previsao?.modos ?? []);
    // ⚠️ Pelo VALOR, e não só pelo toque: um rascunho reaberto com 130 UN tem de mostrar o campo.
    const livre = outra || e.medida !== "RECEITAS" || !RAPIDAS.some(([v]) => v === e.quantidade);
    return (
      <TelaTarefa titulo={e.receita.produto} aoVoltar={limpar} rodape={
        <>
          <p className="text-center text-[20px] font-extrabold leading-tight" id="produzir-conta" aria-live="polite">
            {erroPrevisao ? <span className="text-[14.5px] font-semibold text-erro">{erroPrevisao}</span>
              : previsao ? <>{plural(previsao.lotes, "receita", "receitas")} = {qtd(previsao.quantidade)} {um}</>
                : n > 0 ? "Calculando…" : "Diga quanto você fez"}
          </p>
          <BotaoPrincipal id="produzir-enviar" ocupado={ocupado}
                          disabled={!previsao || (demais && !conferido)} onClick={() => void produzir()}>
            Produzir
          </BotaoPrincipal>
        </>
      }>
        {e.agenda && (
          <p className="text-[15px] text-suave">
            Na agenda: <b className="text-tinta">{qtd(e.agenda.quantidade)} {e.agenda.um_estoque}</b>
            {e.agenda.modo ? ` · ${e.agenda.modo}` : ""}. Se saiu diferente, corrija.
          </p>
        )}
        <Grupo titulo="Quanto você fez?">
          {!livre && (
            <div className="grid grid-cols-4 gap-2" role="group" aria-label="Quantas receitas">
              {RAPIDAS.map(([valor, rotulo]) => (
                <button key={valor} type="button" data-receitas={valor}
                        aria-pressed={e.medida === "RECEITAS" && e.quantidade === valor}
                        className={`btn min-h-[64px] text-[22px] ${
                          e.medida === "RECEITAS" && e.quantidade === valor ? "btn-primario" : "btn-secundario"}`}
                        onClick={() => setE({ ...e, quantidade: valor, medida: "RECEITAS" })}>
                  {rotulo}
                </button>
              ))}
            </div>
          )}
          {livre ? (
            <div className="flex flex-col gap-3">
              <Quantidade rotulo="Quantidade" valor={e.quantidade}
                          aoMudar={(quantidade) => setE({ ...e, quantidade })} />
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3" role="group" aria-label="Em que medida">
                {([["RECEITAS", "receitas"], ["PORCOES", e.receita.um_estoque ?? "unidades"],
                   // ⚠️ Só quando é outra unidade: duas opções iguais não são escolha.
                   ...(e.receita.rendimento_um && e.receita.rendimento_um !== e.receita.um_estoque
                     ? [["RENDIMENTO", e.receita.rendimento_um]] : [])] as [Medida, string][]).map(([valor, rotulo]) => (
                  <button key={valor} type="button" data-medida={valor} aria-pressed={e.medida === valor}
                          className={`btn min-h-[52px] ${e.medida === valor ? "btn-primario" : "btn-secundario"}`}
                          // ⚠️ Zera o número: 130 UN não pode virar 130 receitas num toque.
                          onClick={() => valor !== e.medida && setE({ ...e, medida: valor, quantidade: "" })}>
                    {rotulo}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <button type="button" className="btn btn-terciario self-start" id="produzir-outra"
                    onClick={() => setOutra(true)}>
              Outra quantidade
            </button>
          )}
        </Grupo>

        {!!modos.length && (
          <Grupo titulo="De que jeito?">
            {[{ id: null, nome: "O de sempre", quantidade_sugerida: null }, ...modos].map((m) => (
              <Opcao key={m.id ?? 0} titulo={m.nome} marcada={e.id_modo === m.id}
                     onClick={() => {
                       if (m.quantidade_sugerida) setOutra(true);
                       setE({ ...e, id_modo: m.id, ...(m.quantidade_sugerida
                         ? { quantidade: naHora(m.quantidade_sugerida), medida: "PORCOES" as Medida } : {}) });
                     }} />
            ))}
          </Grupo>
        )}

        {previsao && (
          <p className="text-[15px]" id="produzir-destino">
            Entra em <b>{previsao.local_destino ?? "—"}</b>.
          </p>
        )}
        {demais && (
          <ConfereQuantidade conferido={conferido} aoConferir={setConferido}
            texto={`O normal é ${qtd(e.receita.costume)} ${um}, e você está lançando ${qtd(previsao!.quantidade)}.`} />
        )}
        {!!faltando.length && (
          <Aviso tipo="info">
            <span id="produzir-falta">
              Pelo sistema, falta: {faltando.slice(0, 4).map((i) =>
                `${i.produto} (${qtd(i.falta)} ${i.um_estoque ?? ""})`).join(", ")}
              {faltando.length > 4 ? ` e mais ${faltando.length - 4}` : ""}. Dá para produzir mesmo
              assim. Avise o gestor.
            </span>
          </Aviso>
        )}

        {!e.agenda && (mudar ? (
          <div className="flex flex-col gap-4">
            {locais.length > 1 && (
              <Grupo titulo="Onde entra?">
                <Opcao titulo="No local de sempre" marcada={e.id_local === null}
                       onClick={() => setE({ ...e, id_local: null })} />
                {locais.map((l) => (
                  <Opcao key={l.id_local} titulo={l.local} marcada={e.id_local === l.id_local}
                         onClick={() => setE({ ...e, id_local: l.id_local })} />
                ))}
              </Grupo>
            )}
            <Campo rotulo="Observação" opcional>
              <input className="campo h-[52px]" maxLength={240} value={e.observacao}
                     onChange={(x) => setE({ ...e, observacao: x.target.value })} />
            </Campo>
          </div>
        ) : (
          <button type="button" className="btn btn-terciario self-start" onClick={() => setMudar(true)}>
            Mudar algo
          </button>
        ))}
      </TelaTarefa>
    );
  }

  const receitaDe = new Map(opcoes?.receitas.map((r) => [r.id_produto, r]));
  const achadas = (opcoes?.receitas ?? []).filter((r) => casaBusca(r.produto, busca));
  return (
    <TelaTarefa titulo="O que você fez?">
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!opcoes ? (erro ? null : <Carregando />) : (
        <>
          {!!opcoes.agenda.length && !busca && (
            <Grupo titulo="Na agenda">
              {opcoes.agenda.map((l) => (
                <Opcao key={l.id} data-agenda={l.id} titulo={l.produto}
                       detalhe={<>{qtd(l.quantidade)} {l.um_estoque}{l.modo ? ` · ${l.modo}` : ""}
                         {l.atrasada && <b className="text-erro"> · atrasado</b>}</>}
                       onClick={() => escolher(receitaDe.get(l.id_produto)!, l)} />
              ))}
            </Grupo>
          )}
          <label>
            <span className="rotulo-campo">Procurar receita</span>
            <input id="produzir-busca" type="search" className="campo mt-1 h-[52px]" autoComplete="off"
                   placeholder="nome da receita" value={busca} onChange={(x) => setBusca(x.target.value)} />
          </label>
          <Grupo titulo={busca ? "Receitas encontradas" : "Receitas"}>
            {!achadas.length && (
              <Vazio>{busca ? `Nenhuma receita com “${busca}”.` : "Nenhuma receita pronta. Fale com o gestor."}</Vazio>
            )}
            {/* ⚠️ As da pessoa vêm primeiro; o resto se acha procurando. */}
            {achadas.slice(0, 30).map((r) => {
              const foto = urlArquivo(r.foto_url);
              return (
                <Opcao key={r.id_produto} data-receita={r.id_produto} titulo={r.produto} detalhe={r.setor}
                       direita={foto ? (
                         // eslint-disable-next-line @next/next/no-img-element
                         <img src={foto} alt="" loading="lazy" className="h-12 w-12 shrink-0 rounded-lg object-cover" />
                       ) : undefined}
                       onClick={() => escolher(r, null)} />
              );
            })}
            {achadas.length > 30 && (
              <p className="text-[14px] text-suave">
                Há mais {achadas.length - 30}. Escreva o nome para achar.
              </p>
            )}
          </Grupo>
        </>
      )}
    </TelaTarefa>
  );
}
