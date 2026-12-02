"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { diaLocal, somarDias } from "@/lib/datas";
import { useAviso } from "@/components/aviso-flutuante";
import { useSessao } from "@/lib/sessao";
import { Local } from "@/lib/cadastros";
import { Aviso, Campo, Carregando, Cartao, Confirmacao, Etiqueta, Vazio } from "@/components/ui";
import BuscaCadastro from "@/components/busca-cadastro";
import { fonteDaLista, ItemBusca } from "@/lib/busca-cadastro";

import { plural, qtd } from "@/lib/numeros";
/**
 * A agenda de produção — o PLANO, que é diferente do que já aconteceu.
 *
 * Registrar produção diz que ela foi feita. Aqui fica o passo anterior:
 * "amanhã a gente faz 20 kg de massa". É onde a cozinha se organiza e onde o
 * estoque mínimo vira decisão em vez de susto no meio do serviço.
 *
 * A agenda **não mexe no estoque**. Quem mexe é a produção, quando a linha é
 * cumprida — e aí a quantidade pode sair diferente da planejada, porque o que
 * vale é o que saiu do fogão.
 */

type Ficha = {
  id: number;
  id_produto: number;
  produto: string;
  versao: number;
  status: string;
  rendimento_um: string | null;
};

type Linha = {
  id: number;
  id_produto: number;
  codigo: string;
  produto: string;
  um_estoque: string | null;
  data_prevista: string;
  quantidade: number;
  status: string;
  origem: string;
  observacao: string | null;
  local: string | null;
  /** O modo de rendimento PLANEJADO. Nulo = o padrão. */
  modo: string | null;
  saldo_atual: number;
  estoque_minimo: number | null;
  atrasada: boolean;
  criado_por: string | null;
  produzido_por: string | null;
};

type Sugestao = {
  id_produto: number;
  codigo: string;
  produto: string;
  um_estoque: string | null;
  estoque_minimo: number;
  saldo: number;
  sugerido: number;
};

type Resposta = {
  linhas: Linha[];
  resumo: { hoje: number; atrasadas: number; proximas: number; sugestoes: number };
  sugestoes: Sugestao[];
};


const dia = (d: string) => new Date(d + "T12:00").toLocaleDateString("pt-BR");

const amanha = () => somarDias(1);

export default function AgendaProducao({
  fichas,
  aoProduzir,
}: {
  fichas: Ficha[];
  // ⚠️ **`locais` saiu da lista de props** (15/09/2026): a agenda deixou de
  // oferecer as prateleiras da casa e passa a perguntar as DO PRODUTO. Manter o
  // parâmetro sem uso seria deixar a porta velha encostada.
  aoProduzir: () => void;
}) {
  const aviso = useAviso();
  const { pode } = useSessao();
  const podeProduzir = pode("producao.registrar");

  const [dados, setDados] = useState<Resposta | null>(null);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [f, setF] = useState({
    id_produto: "", quantidade: "",
    /** Em que a quantidade foi digitada — ver a nota do seletor lá embaixo.
        ⚠️ Nasce em RECEITAS, como na aba de registrar: é assim que a cozinha
        pensa, e um padrão diferente por aba seria uma armadilha. O servidor
        segue com `PORCOES`, e a tela manda o campo sempre. */
    medida: "RECEITAS" as "PORCOES" | "RECEITAS" | "RENDIMENTO",
    /** Qual MODO de rendimento. Vazio = o padrão, ou o que a prateleira herda. */
    id_modo: "",
    data: amanha(), rotulo: "", id_local: "",
  });
  // Quanto vai sair de fato de cada linha. Começa no planejado — o caso comum
  // é produzir o que se planejou, e quem digitar por cima está corrigindo.
  const [saida, setSaida] = useState<Record<number, string>>({});
  const [confirmando, setConfirmando] = useState<Linha | null>(null);
  const [cancelando, setCancelando] = useState<Linha | null>(null);
  /** A produção que acabou de sair, à espera do "emitir as etiquetas?". */
  const [etiquetar, setEtiquetar] = useState<{ id: number; produto: string } | null>(null);
  const router = useRouter();
  /**
   * 🔑 **As prateleiras DESTE produto, e não as da casa** (15/09/2026, pedido do
   * dono: *"quando agendo uma produção, os setores/prateleira deveriam ser
   * somente as que o produto pertence"*).
   *
   * O seletor oferecia todos os locais ativos da loja — e produzir para uma
   * prateleira onde o produto não mora não é um erro que a tela pegue: ele
   * aparece semanas depois, no inventário, como sobra num canto e falta noutro.
   *
   * ⚠️ **Vem de `/produtos/{id}/locais`**, que é a mesma lista do cartão "Onde
   * este produto fica": quem declara a prateleira é o cadastro, e ter duas
   * respostas para "onde este produto pode estar" seria ter duas verdades.
   */
  const [locaisDoProduto, setLocaisDoProduto] = useState<
    { id_local: number; local: string; setor?: string | null }[] | null
  >(null);

  useEffect(() => {
    const id = Number(f.id_produto);
    if (!id) {
      setLocaisDoProduto(null);
      return;
    }
    let valeu = true;
    api
      .get<{ id_local: number; local: string; setor?: string | null }[]>(
        `/produtos/${id}/locais`)
      .then((r) => valeu && setLocaisDoProduto(r))
      .catch(() => valeu && setLocaisDoProduto([]));
    return () => {
      valeu = false;
    };
  }, [f.id_produto]);

  /**
   * 🔑 **Os MODOS de rendimento desta ficha** (16/09/2026, pedido do dono). A
   * lista vem da MESMA rota que a produção usa (`/producao-agenda/necessario`):
   * ter uma segunda porta para "quais modos esta ficha tem" seria ter duas
   * respostas para a mesma pergunta.
   * ⚠️ Silencioso quando falha: produto sem ficha homologada responde 400, e a
   * tela simplesmente não oferece modo nenhum — que é o certo.
   */
  const [modos, setModos] = useState<
    { id: number; nome: string; quantidade_sugerida: number | null;
      local: string | null; setor: string | null }[]
  >([]);

  /** 🔑 As duas pontas (137): quem produz e onde o pronto entra — da MESMA prévia. */
  const [pontas, setPontas] = useState<
    { setor_que_produz?: string | null; local_destino?: string | null } | null
  >(null);

  useEffect(() => {
    const id = Number(f.id_produto);
    if (!id) {
      setModos([]);
      setPontas(null);
      return;
    }
    let valeu = true;
    api
      .get<{ modos?: typeof modos; setor_que_produz?: string | null;
             local_destino?: string | null }>(
        `/producao-agenda/necessario?id_produto=${id}&quantidade=1` +
          (f.id_local ? `&id_local=${f.id_local}` : ""))
      .then((r) => {
        if (!valeu) return;
        setModos(r.modos ?? []);
        setPontas({ setor_que_produz: r.setor_que_produz, local_destino: r.local_destino });
      })
      .catch(() => {
        if (!valeu) return;
        setModos([]);
        setPontas(null);
      });
    return () => {
      valeu = false;
    };
  }, [f.id_produto, f.id_local]);

  const carregar = useCallback(async () => {
    try {
      setDados(await api.get<Resposta>("/producao-agenda"));
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, []);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  // Só entra na agenda o que se produz PARA ESTOQUE — o feito na hora nasce e
  // morre na venda, e o servidor recusa agendá-lo.
  const fonteReceitas = useMemo(
    () =>
      fonteDaLista(
        "Buscar receita",
        "receita",
        fichas.map((x) => ({
          id: x.id_produto,
          codigo: null,
          nome: x.produto,
          detalhe: `ficha v${x.versao}`,
        })),
        "nome do prato",
      ),
    [fichas],
  );

  async function agendar(e: FormEvent) {
    e.preventDefault();
    setOcupado(true);
    try {
      const r = await api.post<{ message: string }>("/producao-agenda", {
        id_produto: Number(f.id_produto),
        quantidade: Number(f.quantidade.replace(",", ".")),
        // 🔑 **A agenda guarda sempre a unidade de ESTOQUE**, e o servidor
        // traduz na porta: quem agenda "2 receitas" deixa 130 UN no plano, e
        // daí para dentro — resumo do dia, folha da bancada, produção que
        // fecha a linha — ninguém precisa lembrar de traduzir.
        medida: f.medida,
        id_modo: f.id_modo ? Number(f.id_modo) : null,
        data_prevista: f.data,
        // 🔑 **Para QUAL prateleira** (migração 066, pedido do dono: "ao programar
        // a produção seleciona qual local será produzido"). A agenda já guardava
        // `id_local` desde o começo e a tela nunca o mandava: caía sempre no local
        // padrão do produto — e com rendimento por destino isso passaria a
        // escolher o rendimento errado, calado.
        // ⚠️ Vazio segue mandando nulo, e o servidor usa o padrão do produto.
        id_local: f.id_local ? Number(f.id_local) : null,
      });
      aviso.sucesso(r.message);
      setF({ id_produto: "", quantidade: "", medida: f.medida, id_modo: "", data: f.data,
             rotulo: "", id_local: "" });
      await carregar();
    } catch (err) {
      aviso.erro(err instanceof Error ? err.message : "Não foi possível agendar");
    } finally {
      setOcupado(false);
    }
  }

  const quantoSai = (l: Linha) => saida[l.id] ?? String(Number(l.quantidade));

  async function produzirLinha(l: Linha) {
    const valor = Number(quantoSai(l).replace(",", "."));
    if (!valor || valor <= 0) {
      aviso.erro("Quantidade tem de ser maior que zero.");
      setConfirmando(null);
      return;
    }
    setOcupado(true);
    try {
      const r = await api.post<{ message: string; id: number }>(`/producao-agenda/${l.id}/produzir`, {
        quantidade: valor,
      });
      aviso.sucesso(r.message);
      setConfirmando(null);
      // 🔑 O que acabou de sair do fogão é o que se etiqueta (pedido do dono, 22/10/2026).
      if (pode("etiquetas.imprimir")) setEtiquetar({ id: r.id, produto: l.produto });
      setSaida((a) => {
        const { [l.id]: _fora, ...resto } = a;
        return resto;
      });
      await carregar();
      aoProduzir();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível produzir");
    } finally {
      setOcupado(false);
    }
  }

  async function cancelar(l: Linha) {
    setOcupado(true);
    try {
      await api.delete(`/producao-agenda/${l.id}`);
      aviso.sucesso(`${l.produto} saiu da agenda de ${dia(l.data_prevista)}.`);
      setCancelando(null);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível cancelar");
    } finally {
      setOcupado(false);
    }
  }

  async function agendarSugestoes() {
    setOcupado(true);
    try {
      const r = await api.post<{ message: string }>("/producao-agenda/das-sugestoes");
      aviso.sucesso(r.message);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível agendar");
    } finally {
      setOcupado(false);
    }
  }

  if (erro) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!dados) return <Carregando />;

  const porDia = dados.linhas.reduce<Record<string, Linha[]>>((mapa, l) => {
    (mapa[l.data_prevista] ??= []).push(l);
    return mapa;
  }, {});
  const hoje = diaLocal();

  return (
    <div className="flex flex-col gap-6">
      {/* O alerta diz "vai faltar" e para por aí. Este cartão é o que
          transforma o aviso em plano — o passo que costuma não acontecer. */}
      {!!dados.sugestoes.length && (
        <Cartao
          titulo="Vai faltar, e a casa produz"
          descricao="Abaixo do mínimo, com ficha homologada e sem nada marcado na agenda."
          acao={
            <button
              className="btn btn-primario"
              onClick={() => void agendarSugestoes()}
              aria-busy={ocupado} disabled={ocupado}
            >
              Pôr todas na agenda de amanhã
            </button>
          }
        >
          <ul className="flex flex-col gap-px bg-linha">
            {dados.sugestoes.map((s) => (
              <li
                key={s.id_produto}
                className="flex flex-wrap items-center justify-between gap-3 bg-superficie py-2.5"
              >
                <span>
                  <span className="font-medium">{s.produto}</span>
                  <span className="block text-[12.5px] text-suave">
                    tem {qtd(s.saldo)} {s.um_estoque} · mínimo {qtd(s.estoque_minimo)}
                  </span>
                </span>
                <span className="mono text-[14px] text-erva">
                  produzir {qtd(s.sugerido)} {s.um_estoque}
                </span>
              </li>
            ))}
          </ul>
        </Cartao>
      )}

      <Cartao
        titulo="Agendar produção"
        descricao="O plano não mexe no estoque — quem mexe é a produção, quando a linha for cumprida."
      >
        <form onSubmit={agendar} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Campo rotulo="O que produzir" className="sm:col-span-2">
            <BuscaCadastro
              fonte={fonteReceitas}
              required
              selecionado={
                f.id_produto ? { id: Number(f.id_produto), rotulo: f.rotulo } : null
              }
              aoEscolher={(item: ItemBusca | null) =>
                setF({
                  ...f,
                  id_produto: item ? String(item.id) : "",
                  rotulo: item?.nome ?? "",
                  // 🔴 O local e o modo eram do produto anterior (169): a tela mostrava
                  // "a do produto" e enviava a prateleira antiga.
                  id_local: "",
                  id_modo: "",
                })
              }
            />
          </Campo>
          {/* 🔑 **Para qual prateleira** — e é ela que decide o rendimento quando
              a ficha tem destinos: a massa que vai para a vitrine passa pelo forno
              e não rende o mesmo que a que vai para a câmara. */}
          <Campo
            className="sm:col-span-2"
            rotulo="Para qual prateleira"
            dica={
              !f.id_produto
                ? "escolha o preparo primeiro"
                : locaisDoProduto && !locaisDoProduto.length
                  ? "este preparo ainda não está em prateleira nenhuma — acrescente no cadastro dele"
                  : "vazio = a do produto"
            }
          >
            <select
              className="campo"
              aria-label="Prateleira de destino"
              value={f.id_local}
              disabled={!f.id_produto}
              onChange={(e) => setF({ ...f, id_local: e.target.value })}
            >
              <option value="">— a do produto —</option>
              {/* ⚠️ Só as prateleiras onde o preparo MORA. A lista da casa
                  inteira deixava agendar para um canto em que ele nunca esteve,
                  e o erro só apareceria na contagem do fim do mês. */}
              {(locaisDoProduto ?? []).map((l) => (
                <option key={l.id_local} value={l.id_local}>
                  {l.local}
                  {l.setor ? ` · ${l.setor}` : ""}
                </option>
              ))}
            </select>
            {pontas && (pontas.setor_que_produz || pontas.local_destino) && (
              <span className="mt-1.5 block text-[13px] text-suave" id="agenda-pontas">
                {pontas.setor_que_produz ? `Produz: ${pontas.setor_que_produz} → ` : ""}
                Entra em: <b className="text-tinta">{pontas.local_destino ?? "—"}</b>
              </span>
            )}
          </Campo>
          {/* 🔑 **O MODO de rendimento**, e ele fica GRAVADO na linha: cumprir a
              agenda três dias depois pelo rendimento padrão seria a quantidade
              certa saindo da receita errada.
              ⚠️ Só aparece quando a ficha TEM modos — quase nenhuma tem. */}
          {!!modos.length && (
            <Campo rotulo="Modo de rendimento" className="sm:col-span-2">
              <select
                className="campo"
                value={f.id_modo}
                onChange={(e) => {
                  const escolhido = modos.find((m) => String(m.id) === e.target.value);
                  setF({
                    ...f,
                    id_modo: e.target.value,
                    medida: escolhido?.quantidade_sugerida ? "PORCOES" : f.medida,
                    quantidade: escolhido?.quantidade_sugerida
                      ? String(escolhido.quantidade_sugerida)
                      : f.quantidade,
                  });
                }}
              >
                <option value="">Padrão — a receita toda</option>
                {modos.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.nome}
                    {m.local ? ` · ${m.local}` : m.setor ? ` · ${m.setor}` : ""}
                  </option>
                ))}
              </select>
            </Campo>
          )}
          <Campo rotulo="Quantidade">
            <input
              className="campo mono"
              inputMode="decimal"
              required
              value={f.quantidade}
              onChange={(e) => setF({ ...f, quantidade: e.target.value })}
            />
          </Campo>
          {/* 🔑 **A medida tem CAMPO PRÓPRIO** (15/09/2026, pedido do dono:
              *"informar se vamos produzir X porções ou X rendimentos"*). "2"
              sozinho não distingue dois cookies de duas receitas de 65 — e foi
              essa ambiguidade que fez uma produção inteira entrar como duas
              unidades. ⚠️ A primeira versão enfiava o seletor dentro do campo do
              número e os dois brigavam pela mesma coluna: o `.campo` tem 16px
              de fonte (para o iPhone não dar zoom) e o seletor estourava a
              linha, sobrando meia dúzia de caracteres para a quantidade. */}
          <Campo
            rotulo="Medida"
            dica={f.medida === "RECEITAS" ? "voltas inteiras da ficha"
              : f.medida === "RENDIMENTO" ? "na unidade em que a receita rende"
                : "na unidade do produto"}
          >
            <select
              className="campo"
              value={f.medida}
              onChange={(e) => setF({ ...f, medida: e.target.value as "PORCOES" | "RECEITAS" | "RENDIMENTO" })}
            >
              <option value="PORCOES">porções</option>
              <option value="RECEITAS">receitas</option>
              <option value="RENDIMENTO">no rendimento</option>
            </select>
          </Campo>
          <Campo rotulo="Para quando">
            <input
              className="campo"
              type="date"
              required
              value={f.data}
              onChange={(e) => setF({ ...f, data: e.target.value })}
            />
          </Campo>
          <div className="flex items-end">
            <button className="btn btn-primario" type="submit" aria-busy={ocupado} disabled={ocupado}>
              {ocupado ? "Agendando…" : "Pôr na agenda"}
            </button>
          </div>
        </form>
      </Cartao>

      <Cartao
        titulo="O que está marcado"
        descricao={
          dados.resumo.atrasadas
            ? `${plural(dados.resumo.atrasadas, "linha", "linhas")} do passado ainda esperando — ou se produz, ou se cancela.`
            : "Do que ficou para trás até o que vem."
        }
      >
        {!dados.linhas.length ? (
          <Vazio>Nada agendado. A cozinha decide o dia, não a véspera.</Vazio>
        ) : (
          <div className="flex flex-col gap-5">
            {Object.entries(porDia).map(([data, linhas]) => (
              <div key={data}>
                <p className="rotulo mb-2">
                  {data === hoje ? "hoje" : dia(data)}
                  {data < hoje && <span className="text-erro"> · atrasado</span>}
                </p>
                <ul className="flex flex-col gap-px bg-linha">
                  {linhas.map((l) => (
                    <li
                      key={l.id}
                      className="flex flex-wrap items-center justify-between gap-3 bg-superficie py-3"
                    >
                      <span className="min-w-0">
                        {/* O nome abre a folha da produção: quanto de cada
                            insumo, quanto existe e o que falta. Quem vai para a
                            bancada precisa disso antes de ligar o forno. */}
                        <Link
                          href={`/producao/${l.id}`}
                          className="link-registro font-medium"
                        >
                          {l.produto}
                        </Link>
                        <span className="mono ml-2 text-[13px] text-erva">
                          {qtd(l.quantidade)} {l.um_estoque}
                        </span>
                        {/* ⚠️ O modo PLANEJADO fica à vista: quem olha a agenda
                            precisa ver que aquele lote é "Mini", não a receita
                            padrão — é ele que divide o consumo quando a linha
                            for cumprida. */}
                        {l.modo && (
                          <span className="ml-2">
                            <Etiqueta>{l.modo}</Etiqueta>
                          </span>
                        )}
                        <span className="block text-[12.5px] text-suave">
                          tem {qtd(l.saldo_atual)} {l.um_estoque} em estoque
                          {l.estoque_minimo !== null && ` · mínimo ${qtd(l.estoque_minimo)}`}
                          {l.origem === "ALERTA" && " · veio do alerta"}
                        </span>
                      </span>
                      <span className="flex flex-wrap items-center gap-3">
                        {l.atrasada && <Etiqueta cor="alerta">atrasada</Etiqueta>}
                        {podeProduzir && (
                          <>
                            {/* A quantidade fica À VISTA e editável: a cozinha
                                rende diferente do plano, e descobrir isso
                                dentro de um popup é tarde demais. */}
                            <label className="flex items-center gap-2">
                              {/* "sai" lia como saída de ESTOQUE, que é o
                                  contrário: produzir faz o pronto ENTRAR. */}
                              <span className="rotulo">produz</span>
                              <input
                                className="campo mono w-[92px] py-1.5 text-right"
                                inputMode="decimal"
                                value={quantoSai(l)}
                                onChange={(e) =>
                                  setSaida({ ...saida, [l.id]: e.target.value })
                                }
                              />
                              <span className="text-[13px] text-suave">{l.um_estoque}</span>
                            </label>
                            <button
                              className="btn btn-secundario"
                              onClick={() => setConfirmando(l)}
                              aria-busy={ocupado} disabled={ocupado}
                            >
                              Produzir
                            </button>
                          </>
                        )}
                        <button
                          className="link-acao link-acao-erro"
                          // ⚠️ Fica ao lado de "Produzir": um toque torto apagava o plano.
                          onClick={() => setCancelando(l)}
                          aria-busy={ocupado} disabled={ocupado}
                        >
                          cancelar
                        </button>
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </Cartao>

      {confirmando && (
        <Confirmacao
          titulo="Confirmar a produção"
          rotuloConfirmar="Produzir"
          ocupado={ocupado}
          aoCancelar={() => setConfirmando(null)}
          aoConfirmar={() => void produzirLinha(confirmando)}
        >
          <p>
            Produzir{" "}
            <b className="mono">
              {quantoSai(confirmando)} {confirmando.um_estoque}
            </b>{" "}
            de <b>{confirmando.produto}</b>?
          </p>
          {Number(quantoSai(confirmando).replace(",", ".")) !==
            Number(confirmando.quantidade) && (
            <p className="mt-2 text-[13.5px] text-alerta">
              O plano era {qtd(confirmando.quantidade)} {confirmando.um_estoque} — a agenda
              guarda os dois números.
            </p>
          )}
          <p className="mt-3 text-[13.5px] text-suave">
            Isto baixa os ingredientes da ficha e devolve o pronto ao estoque. Nada aqui se
            apaga: correção é estorno.
          </p>
        </Confirmacao>
      )}

      {cancelando && (
        <Confirmacao
          titulo="Tirar da agenda?"
          rotuloConfirmar="Tirar da agenda"
          rotuloCancelar="Manter"
          perigo
          ocupado={ocupado}
          aoCancelar={() => setCancelando(null)}
          aoConfirmar={() => void cancelar(cancelando)}
        >
          <p>
            <b>{cancelando.produto}</b>, {qtd(cancelando.quantidade)} {cancelando.um_estoque}, sai
            da agenda de {dia(cancelando.data_prevista)}. O estoque não muda.
          </p>
        </Confirmacao>
      )}

      {etiquetar && <PerguntaEtiquetas producao={etiquetar} aoFechar={() => setEtiquetar(null)}
                                       aoEmitir={() => router.push(`/etiquetas?producao=${etiquetar.id}`)} />}
    </div>
  );
}

/**
 * 🔑 **Produziu? Etiqueta.** (22/10/2026, pedido do dono: *"ao produzir pela tela da
 * agenda, após criar em produzir, pedir se deseja emitir as etiquetas, se sim, ir para a
 * tela de etiquetas"*). "Sim" abre Etiquetas já com a produção — produto, lote, local e
 * quantidade vêm dela. Só aparece para quem pode imprimir etiqueta.
 */
export function PerguntaEtiquetas({ producao, aoEmitir, aoFechar }: {
  producao: { id: number; produto: string };
  aoEmitir: () => void;
  aoFechar: () => void;
}) {
  return (
    <Confirmacao titulo="Emitir as etiquetas?" rotuloConfirmar="Emitir etiquetas"
                 rotuloCancelar="Agora não" aoConfirmar={aoEmitir} aoCancelar={aoFechar}>
      <p id="pergunta-etiquetas">
        <b>{producao.produto}</b> foi produzido. Deseja emitir as etiquetas de validade agora?
      </p>
      <p className="mt-2 text-[13.5px] text-suave">
        A tela de etiquetas abre com esta produção: produto, lote e quantidade já preenchidos.
      </p>
    </Confirmacao>
  );
}
