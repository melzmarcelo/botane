"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAviso } from "@/components/aviso-flutuante";
import { useRouter } from "next/navigation";
import { useSessao } from "@/lib/sessao";
import { Aviso, Campo, Carregando, Cartao, Etiqueta } from "@/components/ui";

import { plural } from "@/lib/numeros";
import RevisarCanceladosPdv from "./pdv-revisar-cancelados";
/**
 * PDV Legal — a credencial, o teste de conexão e a busca das vendas.
 *
 * ⚠️ **A senha e o token do grupo nunca voltam do servidor**, nem para
 * preencher o campo: os inputs abrem VAZIOS e o que está guardado aparece na
 * dica, mascarado. Um campo preenchido com bolinhas seria enviado de volta como
 * bolinhas no primeiro salvar — e a credencial de verdade se perderia.
 */

type Config = {
  configurada: boolean;
  modo: string;
  ativa: boolean;
  username: string | null;
  password: string | null;
  client_id: string | null;
  client_secret: string | null;
  ultima_sincronizacao: string | null;
  ultimo_status: string | null;
  ultima_mensagem: string | null;
  importador_disponivel: boolean;
  filiais: string | null;
  enviar_ao_pdv: boolean;
  /** O grupo do cardápio do PDV vira categoria aqui. */
  trazer_categorias: boolean;
  agenda_frequencia: string;
  agenda_hora: number;
  agenda_janela_dias: number | null;
  /** 181: o "a cada hora" só nestes dias (1 = segunda … 7 = domingo) e horário. Nulo = sempre. */
  agenda_dias: number[] | null;
  agenda_hora_de: number | null;
  agenda_hora_ate: number | null;
  /** Quando o agendador RODOU — não é o mesmo que ter trazido venda. */
  agenda_rodou_em: string | null;
  agenda_ultimo_erro: string | null;
  /** A agenda grava venda, e venda tem dono. Sem assinatura ela recusa rodar. */
  agenda_assinada: boolean;
};

/** Uma filial da conta do PDV (`GET /pdv/filiais`). */
type FilialPdv = {
  codigo: string;
  nome: string | null;
  cnpj: string | null;
  cidade: string;
  /** A loja daqui com o mesmo CNPJ — é ela que deve levar este código. */
  loja_do_cnpj: string | null;
  /** As lojas daqui que já têm este código no campo Filiais. */
  usada_em: string[];
};

type ListaFiliais = {
  modo: string;
  /** Preenchido quando esta loja não tem credencial e a consulta usou a de outra. */
  conta_da_loja: string | null;
  filiais: FilialPdv[];
};

const VAZIO = {
  username: "",
  password: "",
  client_id: "",
  client_secret: "",
  modo: "simulado",
  ativa: false,
  filiais: "",
  enviar_ao_pdv: false,
  trazer_categorias: true,
  agenda_frequencia: "MANUAL",
  agenda_hora: "4",
  agenda_janela_dias: "",
  // 181: a janela do "a cada hora" — desligada = o dia inteiro, todos os dias.
  com_janela: false,
  dias: [2, 3, 4, 5, 6] as number[],
  hora_de: "9",
  hora_ate: "18",
};

const DIAS_SEMANA = [[1, "Seg"], [2, "Ter"], [3, "Qua"], [4, "Qui"], [5, "Sex"], [6, "Sáb"], [7, "Dom"]] as const;

export default function PdvLegal() {
  const aviso = useAviso();
  const router = useRouter();
  const { pode, recarregar } = useSessao();
  const podeConfigurar = pode("admin.integracoes");

  const [cfg, setCfg] = useState<Config | null>(null);
  const [form, setForm] = useState(VAZIO);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [filiaisDaConta, setFiliaisDaConta] = useState<ListaFiliais | null>(null);

  const carregar = useCallback(async () => {
    try {
      const c = await api.get<Config>("/pdv/config");
      setCfg(c);
      // ⚠️ Os campos voltam VAZIOS, não mascarados: um campo com bolinhas
      // dentro seria enviado de volta como bolinhas no primeiro salvar. O que
      // já está guardado aparece na etiqueta ao lado, não no input.
      setForm({
        ...VAZIO,
        modo: c.modo,
        ativa: c.ativa,
        filiais: c.filiais ?? "",
        enviar_ao_pdv: !!c.enviar_ao_pdv,
        trazer_categorias: c.trazer_categorias !== false,
        agenda_frequencia: c.agenda_frequencia ?? "MANUAL",
        agenda_hora: String(c.agenda_hora ?? 4),
        agenda_janela_dias: c.agenda_janela_dias ? String(c.agenda_janela_dias) : "",
        com_janela: !!c.agenda_dias?.length,
        dias: c.agenda_dias?.length ? c.agenda_dias : VAZIO.dias,
        hora_de: c.agenda_hora_de != null ? String(c.agenda_hora_de) : VAZIO.hora_de,
        hora_ate: c.agenda_hora_ate != null ? String(c.agenda_hora_ate) : VAZIO.hora_ate,
      });
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, []);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  // 181: a janela só vale no "a cada hora"; nas outras frequências o salvar a tira.
  const janelaAtiva = form.agenda_frequencia === "HORARIA" && form.com_janela;

  async function salvar(e: FormEvent) {
    e.preventDefault();
    if (janelaAtiva && !form.dias.length) {
      aviso.erro("Marque pelo menos um dia da janela.");
      return;
    }
    if (janelaAtiva && Number(form.hora_de) > Number(form.hora_ate)) {
      aviso.erro("A janela começa depois de terminar: confira o horário (de ≤ até).");
      return;
    }
    setOcupado(true);
    try {
      await api.put("/pdv/config", {
        username: form.username || null,
        password: form.password || null,
        client_id: form.client_id || null,
        client_secret: form.client_secret || null,
        modo: form.modo,
        ativa: form.ativa,
        filiais: form.filiais,
        enviar_ao_pdv: form.enviar_ao_pdv,
        trazer_categorias: form.trazer_categorias,
        agenda_frequencia: form.agenda_frequencia,
        agenda_hora: Number(form.agenda_hora || 4),
        // Vazio = janela automática. `Number("")` é 0, que o servidor recusa —
        // e a recusa falaria de um campo deixado em branco de propósito.
        agenda_janela_dias: form.agenda_janela_dias ? Number(form.agenda_janela_dias) : null,
        // 181: lista vazia TIRA a janela (o servidor mantém quando o campo não vem).
        ...(janelaAtiva
          ? { agenda_dias: form.dias, agenda_hora_de: Number(form.hora_de), agenda_hora_ate: Number(form.hora_ate) }
          : { agenda_dias: [] }),
      });
      aviso.sucesso("Credencial do PDV Legal salva, cifrada. Ela não volta pela tela.");
      await carregar();
      // ⚠️ O `/auth/me` carrega UMA vez e leva o `enviar_ao_pdv` que a tela de
      // produto e a de cadastros usam para mostrar (ou esconder) a marca. Sem
      // recarregar aqui, quem acabou de ligar o envio não veria a marca em
      // lugar nenhum até dar F5 — e concluiria que o interruptor não fez nada.
      await recarregar();
    } catch (err) {
      aviso.erro(err instanceof Error ? err.message : "Não foi possível salvar");
    } finally {
      setOcupado(false);
    }
  }

  /**
   * Traz os cupons e os grava como venda.
   *
   * ⚠️ A busca é **dia a dia** no servidor: o `cupom/get` do PDV devolve no
   * máximo 100 registros num intervalo de até 10 dias, exceto quando a data
   * inicial é igual à final. Uma casa com 48 cupons por dia estoura os 100 em
   * três dias — e o corte seria mudo.
   */
  async function sincronizar() {
    setOcupado(true);
    try {
      const r = await api.post<{ message: string; sem_vinculo?: number; falhas?: unknown[] }>(
        "/pdv/sincronizar",
      );
      // ⚠️ Venda que ficou de fora não sai em verde (ver Vendas ▸ buscarNoPdv).
      (r.falhas?.length ? aviso.erro : aviso.sucesso)(r.message, (r.sem_vinculo ?? 0) > 0
        ? { texto: "ver itens sem vínculo", ao: () => router.push("/vendas") }
        : undefined);
      await carregar();
    } catch (err) {
      aviso.erro(err instanceof Error ? err.message : "Não foi possível buscar as vendas");
    } finally {
      setOcupado(false);
    }
  }

  /**
   * 🔑 Completa a forma de pagamento das vendas importadas antes da migração 160.
   * Relê o PDV dia a dia a partir da primeira venda sem forma, até 120 dias por clique, sem
   * criar venda nem mexer em estoque; clicar de novo continua de onde parou.
   */
  async function completarPagamentos() {
    setOcupado(true);
    try {
      const r = await api.post<{ message: string; ainda_sem?: number }>("/pdv/pagamentos/completar");
      aviso.sucesso(r.message + ((r.ainda_sem ?? 0) > 0
        ? `. Ainda faltam ${r.ainda_sem} venda(s): clique de novo para continuar` : ""));
    } catch (err) {
      aviso.erro(err instanceof Error ? err.message : "Não foi possível completar as formas de pagamento");
    } finally {
      setOcupado(false);
    }
  }

  /**
   * Traz o cardápio e monta o de-para.
   *
   * ⚠️ O que a cascata **não** faz é casar código com código: o número do
   * cardápio e o código da casa são espaços de nome diferentes, e casá-los
   * ligou REDBULL a LIMÃO TAITY numa base real. Vinculam o de-para que já
   * existe e o nome idêntico; semelhança vira dica no rascunho, e só.
   */
  async function importarCardapio() {
    setOcupado(true);
    try {
      const r = await api.post<{
        message: string;
        criados: number;
        sem_custo: number;
        // ⚠️ Dois cadastros disputando o mesmo EAN são o mesmo produto — o
        // achado leva à tela que sabe unificá-los.
        ean_de_outro?: number;
      }>("/pdv/cardapio");
      aviso.sucesso(
        r.sem_custo > 0
          ? `${r.message}. ${plural(r.sem_custo, "item", "itens")} ainda sem custo — falta a ficha técnica.`
          : r.message,
        (r.ean_de_outro ?? 0) > 0
          ? { texto: "ver possíveis duplicados", ao: () => router.push("/produtos/duplicados") }
          : r.criados > 0
            ? { texto: "ver os rascunhos criados", ao: () => router.push("/produtos") }
            : undefined,
      );
      await carregar();
    } catch (err) {
      aviso.erro(err instanceof Error ? err.message : "Não foi possível importar o cardápio");
    } finally {
      setOcupado(false);
    }
  }

  async function testar() {
    setOcupado(true);
    try {
      const r = await api.post<{ ok: boolean; modo: string; detalhe: string }>("/pdv/testar");
      if (r.ok) aviso.sucesso(`Conexão ${r.modo}: ${r.detalhe}`);
      else aviso.erro(`Não autenticou (${r.modo}): ${r.detalhe}`);
      await carregar();
    } catch (err) {
      aviso.erro(err instanceof Error ? err.message : "Não foi possível testar");
    } finally {
      setOcupado(false);
    }
  }

  async function verFiliais() {
    setOcupado(true);
    try {
      setFiliaisDaConta(await api.get<ListaFiliais>("/pdv/filiais"));
    } catch (err) {
      aviso.erro(err instanceof Error ? err.message : "Não foi possível listar as filiais");
    } finally {
      setOcupado(false);
    }
  }

  if (erro && !cfg) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!cfg) return <Carregando />;

  const campos = [
    { campo: "username" as const, rotulo: "Usuário de integração", guardado: cfg.username },
    { campo: "password" as const, rotulo: "Senha", guardado: cfg.password, senha: true },
    {
      campo: "client_id" as const,
      rotulo: "client_id",
      dica: "o código do grupo econômico",
      guardado: cfg.client_id,
    },
    {
      campo: "client_secret" as const,
      rotulo: "client_secret",
      dica: "o token do grupo econômico",
      guardado: cfg.client_secret,
      senha: true,
    },
  ];

  return (
    <Cartao
      titulo="PDV Legal"
      descricao="As vendas que alimentam o CMV teórico."
      acao={
        cfg.configurada ? (
          <Etiqueta cor={cfg.ultimo_status === "ERRO" ? "alerta" : "erva"}>
            {cfg.modo}
          </Etiqueta>
        ) : undefined
      }
    >
      <div className="flex flex-col gap-5">
        <form className="flex flex-col gap-4" onSubmit={salvar}>
          <div className="grid gap-4 sm:grid-cols-2">
            {campos.map((c) => (
              <Campo
                key={c.campo}
                rotulo={c.rotulo}
                dica={
                  c.guardado
                    ? `guardado: ${c.guardado} — deixe em branco para manter`
                    : c.dica
                }
              >
                <input
                  className="campo mono"
                  type={c.senha ? "password" : "text"}
                  autoComplete="off"
                  disabled={!podeConfigurar}
                  placeholder={c.guardado ? "•••• (mantém o que está guardado)" : ""}
                  value={form[c.campo]}
                  onChange={(e) => setForm({ ...form, [c.campo]: e.target.value })}
                />
              </Campo>
            ))}
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            {/* ⚠️ Em branco o servidor descobre sozinho — uma casa com uma
                filial só não deveria digitar o código dela. Só é obrigatório
                quando há mais de uma: aí somar todas mudaria o CMV de cada. */}
            <Campo rotulo="Filiais" dica="em branco = descobre sozinho">
              <input
                className="campo mono"
                disabled={!podeConfigurar}
                placeholder="37622 ou 10,20,30"
                value={form.filiais}
                onChange={(e) => setForm({ ...form, filiais: e.target.value })}
              />
            </Campo>
            <Campo rotulo="Modo" dica="real exige os quatro campos preenchidos">
              <select
                className="campo"
                disabled={!podeConfigurar}
                value={form.modo}
                onChange={(e) => setForm({ ...form, modo: e.target.value })}
              >
                <option value="simulado">simulado</option>
                <option value="real">real</option>
              </select>
            </Campo>
            <label className="flex items-end gap-2 pb-2">
              <input
                type="checkbox"
                className="mb-2 h-4 w-4 accent-erva"
                disabled={!podeConfigurar}
                checked={form.ativa}
                onChange={(e) => setForm({ ...form, ativa: e.target.checked })}
              />
              <span className="pb-1.5 text-[14px]">integração ativa</span>
            </label>
          </div>

          {/* 🔑 **A mão inversa.** Até aqui a integração só LÊ do PDV. Escrever
              de volta mexe no sistema que a casa usa para vender, no meio do
              expediente de alguém — por isso é um interruptor separado do
              "integração ativa", nasce DESLIGADO, e ligar é decisão de quem
              responde pelo cardápio. */}
          <section id="envio-pdv" className="rounded border border-linha p-4">
            <label className="flex cursor-pointer items-start gap-3">
              <input
                type="checkbox"
                className="mt-1 h-4 w-4 accent-erva"
                disabled={!podeConfigurar}
                checked={form.enviar_ao_pdv}
                onChange={(e) => setForm({ ...form, enviar_ao_pdv: e.target.checked })}
              />
              <span>
                <span className="block text-[14.5px] font-semibold">
                  Enviar informações ao PDV
                </span>
                <span className="mt-0.5 block max-w-[70ch] text-[13px] leading-snug prosa text-suave">
                  Libera o envio de cadastros daqui para o cardápio do PDV. Entram só os
                  produtos marcados como <b>Integrado com PDV</b> — quem já tem código do
                  PDV nasce marcado. Nada é enviado sozinho: o envio é sempre disparado
                  por alguém.
                </span>
                {/* 🔑 **Este interruptor também decide de quem é o PREÇO**, e
                    sem dizê-lo aqui a consequência fica invisível: quem liga o
                    envio para mandar cadastros daqui perde, sem saber, a
                    atualização automática de preço que vinha do caixa. */}
                <span className="mt-2 block max-w-[70ch] text-[13px] leading-snug prosa text-suave">
                  {form.enviar_ao_pdv ? (
                    <>
                      Com isto ligado, <b>o preço daqui é o que vale</b>: a busca de vendas
                      deixa de trazer o preço do PDV, para não apagar o que foi definido
                      aqui. Para alinhar os dois, use <b>Importar cardápio</b>.
                    </>
                  ) : (
                    <>
                      Desligado, <b>o preço é o do PDV</b>: mudou no caixa, a busca de
                      vendas traz a mudança para cá sozinha.
                    </>
                  )}
                </span>
              </span>
            </label>
          </section>

          {/* 🔑 **A mão PDV → Botané das categorias** (21/10/2026, pedido do dono: "cria
              uma opção se vamos ou não integrar as categorias do PDV para o Botané;
              caso desmarcado, para de sincronizar elas"). Vale para os dois caminhos —
              o Importar cardápio e a busca de vendas — e desligar não apaga nada. */}
          <section id="categorias-pdv" className="rounded border border-linha p-4">
            <label className="flex cursor-pointer items-start gap-3">
              <input
                id="pdv-trazer-categorias"
                type="checkbox"
                className="mt-1 h-4 w-4 accent-erva"
                disabled={!podeConfigurar}
                checked={form.trazer_categorias}
                onChange={(e) => setForm({ ...form, trazer_categorias: e.target.checked })}
              />
              <span>
                <span className="block text-[14.5px] font-semibold">
                  Trazer as categorias do PDV
                </span>
                <span className="mt-0.5 block max-w-[70ch] text-[13px] leading-snug prosa text-suave">
                  {form.trazer_categorias ? (
                    <>
                      O grupo de cada item do cardápio do PDV vira a <b>categoria</b> do
                      produto aqui, e a impressora vira o <b>setor</b> — os dois são criados
                      se ainda não existem.
                    </>
                  ) : (
                    <>
                      Desligado, <b>categoria e setor são só daqui</b>: o Importar cardápio e a
                      busca de vendas não criam nenhum dos dois nem mudam o de produto nenhum.
                      O que já veio fica como está, e o produto novo do PDV nasce sem eles.
                    </>
                  )}
                </span>
              </span>
            </label>
          </section>

          {/* ⚠️ A busca automática existe pela mesma razão que a do Omie: venda
              de sábado que ninguém importa é receita que falta no CMV do fim de
              semana — e a variância sai boa demais, porque o teórico não conta
              o que foi vendido. */}
          <section id="agenda-pdv" className="rounded border border-linha bg-fundo p-4">
            <p className="rotulo">Buscar vendas sozinho</p>
            <p className="mt-1 max-w-[70ch] text-[13px] leading-snug prosa text-suave">
              Sem agendamento, alguém precisa abrir esta tela e clicar em Buscar vendas todo
              dia. O que não for buscado não entra no CMV daquele período.
            </p>
            {/* ⚠️ O que a busca faz ALÉM de trazer venda precisa estar escrito:
                produto novo e preço mudam o CMV, e descobrir isso pelo efeito
                é descobrir tarde. */}
            {/* ⚠️ Desde 20/10/2026, com o envio desligado o PDV é o dono do cadastro e a
                busca ALINHA — este texto dizia o contrário ("só por Importar cardápio"). */}
            <p className="mt-1 max-w-[70ch] text-[13px] leading-snug prosa text-suave">
              Junto com as vendas ela traz o produto que nasceu no PDV e desativa o que foi
              desligado lá.{" "}
              {form.enviar_ao_pdv ? (
                <>
                  Como o cadastro daqui é o que vale, ela não mexe em preço, nome nem
                  categoria — para alinhar, use <b>Importar cardápio</b>.
                </>
              ) : (
                <>
                  Como o PDV é o dono do cadastro, ela também atualiza o que mudou lá: preço,
                  nome curto, fiscais
                  {form.trazer_categorias ? ", setor e categoria" : " (categoria e setor não, que estão desligados acima)"}.
                </>
              )}
            </p>

            <div className="mt-3 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <Campo rotulo="Com que frequência">
                <select
                  className="campo"
                  disabled={!podeConfigurar}
                  value={form.agenda_frequencia}
                  onChange={(e) => setForm({ ...form, agenda_frequencia: e.target.value })}
                >
                  <option value="MANUAL">manual — só quando eu clicar</option>
                  <option value="HORARIA">a cada hora</option>
                  <option value="DIARIA">uma vez por dia</option>
                </select>
              </Campo>

              {/* Cada frequência pede uma pergunta diferente, e só uma. */}
              {form.agenda_frequencia === "DIARIA" && (
                <Campo
                  rotulo="A que hora"
                  dica="0 a 23 — depois do fechamento do caixa"
                >
                  <input
                    className="campo mono"
                    type="number"
                    min={0}
                    max={23}
                    disabled={!podeConfigurar}
                    value={form.agenda_hora}
                    onChange={(e) => setForm({ ...form, agenda_hora: e.target.value })}
                  />
                </Campo>
              )}

              {form.agenda_frequencia !== "MANUAL" && (
                <Campo
                  rotulo="Varrer quantos dias para trás"
                  dica="em branco = desde a última venda importada"
                >
                  <input
                    className="campo mono"
                    type="number"
                    min={1}
                    max={60}
                    placeholder="automático"
                    disabled={!podeConfigurar}
                    value={form.agenda_janela_dias}
                    onChange={(e) => setForm({ ...form, agenda_janela_dias: e.target.value })}
                  />
                </Campo>
              )}
            </div>

            {/* ⚠️ Cada DIA da janela é uma requisição ao PDV — é o único jeito
                sem teto de 100 cupons. O aviso diz a conta, porque "a cada hora"
                não parece caro até alguém multiplicar. */}
            {/* 🔑 181 (03/12/2026, pedido do dono): "Hora em Hora em dias e horários configurados —
                Ter a Sáb, das 9 às 18". Roda na hora cheia (9h, 10h… 18h); o "até" entra. */}
            {form.agenda_frequencia === "HORARIA" && (
              <div className="mt-3 flex flex-col gap-3 rounded-lg border border-linha p-3" id="pdv-janela">
                <label className="flex items-center gap-2">
                  <input type="checkbox" id="pdv-com-janela" checked={form.com_janela} disabled={!podeConfigurar}
                         onChange={(e) => setForm({ ...form, com_janela: e.target.checked })} />
                  Só em alguns dias e horários
                </label>
                {form.com_janela && (
                  <>
                    <div className="flex flex-wrap gap-1.5" role="group" aria-label="Dias da semana">
                      {DIAS_SEMANA.map(([n, nome]) => {
                        const marcado = form.dias.includes(n);
                        return (
                          <button key={n} type="button" data-dia-janela={n} aria-pressed={marcado}
                                  disabled={!podeConfigurar}
                                  onClick={() => setForm({ ...form, dias: marcado
                                    ? form.dias.filter((d) => d !== n) : [...form.dias, n].sort((a, b) => a - b) })}
                                  className={`rounded-full border px-3 py-1 text-[13px] font-semibold ${
                                    marcado ? "border-erva bg-erva-claro text-erva" : "border-linha text-suave"}`}>
                            {nome}
                          </button>
                        );
                      })}
                    </div>
                    <div className="flex flex-wrap items-end gap-3">
                      <Campo rotulo="Das">
                        <select className="campo" id="pdv-hora-de" value={form.hora_de} disabled={!podeConfigurar}
                                onChange={(e) => setForm({ ...form, hora_de: e.target.value })}>
                          {Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{h}h</option>)}
                        </select>
                      </Campo>
                      <Campo rotulo="Até (inclusive)">
                        <select className="campo" id="pdv-hora-ate" value={form.hora_ate} disabled={!podeConfigurar}
                                onChange={(e) => setForm({ ...form, hora_ate: e.target.value })}>
                          {Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{h}h</option>)}
                        </select>
                      </Campo>
                    </div>
                  </>
                )}
                <p className="text-[13px] leading-snug text-alerta" id="pdv-janela-conta">
                  {janelaAtiva && form.dias.length && Number(form.hora_de) <= Number(form.hora_ate) ? (
                    <>
                      Roda às {form.hora_de}h, {Number(form.hora_de) + 1}h… até {form.hora_ate}h
                      {" — "}{(Number(form.hora_ate) - Number(form.hora_de) + 1) * form.dias.length} buscas por
                      semana, cada uma com <b>uma requisição por dia da janela</b>. A venda feita depois da última
                      hora entra na primeira busca do próximo dia marcado.
                    </>
                  ) : (
                    <>
                      A cada hora são 24 buscas por dia, e cada busca faz{" "}
                      <b>uma requisição por dia da janela</b>. Se a casa fecha o caixa uma vez, uma
                      vez por dia traz exatamente o mesmo resultado.
                    </>
                  )}
                </p>
              </div>
            )}

            {/* ⚠️ Duas datas diferentes: quando o agendador RODOU e quando
                alguma venda chegou. Sem as duas, "não roda" e "roda e não acha
                nada" ficam indistinguíveis — e a segunda é o normal de domingo. */}
            {cfg.agenda_rodou_em && (
              <p className="mt-3 text-[13px] text-suave">
                Última tentativa automática em{" "}
                {new Date(cfg.agenda_rodou_em).toLocaleString("pt-BR")}
                {cfg.ultima_sincronizacao && (
                  <>
                    {" · "}última venda nova em{" "}
                    {new Date(cfg.ultima_sincronizacao).toLocaleString("pt-BR")}
                  </>
                )}
              </p>
            )}
            {cfg.agenda_frequencia !== "MANUAL" && !cfg.agenda_assinada && (
              <div className="mt-3">
                <Aviso tipo="info">
                  A agenda não sabe quem a ligou, e venda tem dono — ela vai recusar rodar.
                  Salve o agendamento de novo para assiná-lo.
                </Aviso>
              </div>
            )}
            {cfg.agenda_ultimo_erro && (
              <div className="mt-3">
                <Aviso tipo="erro">
                  A última busca automática falhou: {cfg.agenda_ultimo_erro}. O agendador{" "}
                  <b>não insiste</b> — a próxima tentativa é no horário seguinte, porque
                  repetir uma credencial recusada só queima tentativa de login.
                </Aviso>
              </div>
            )}
          </section>

          <p className="text-[13px] leading-snug text-suave">
            A senha e o token do grupo são guardados <b>cifrados</b> e nunca voltam pela API —
            a tela mostra só os últimos dígitos. O Bearer token do PDV vale cerca de seis horas
            e fica só na memória do servidor: reiniciar pede um novo, o que é barato.
          </p>

          <div className="flex flex-wrap gap-2">
            {podeConfigurar && (
              <button className="btn btn-primario" type="submit" aria-busy={ocupado} disabled={ocupado}>
                Salvar
              </button>
            )}
            <button
              className="btn btn-secundario"
              type="button"
              onClick={testar}
              aria-busy={ocupado} disabled={ocupado}
            >
              Testar conexão
            </button>
            <button
              className="btn btn-secundario"
              type="button"
              id="pdv-ver-filiais"
              onClick={verFiliais}
              aria-busy={ocupado} disabled={ocupado}
              title="Lista as filiais da conta do PDV, com o código de cada uma"
            >
              Ver filiais da conta
            </button>
            {cfg.configurada && (
              <>
                <button
                  className="btn btn-secundario"
                  type="button"
                  onClick={sincronizar}
                  aria-busy={ocupado} disabled={ocupado}
                  title="Traz os cupons do PDV e grava como venda"
                >
                  Buscar vendas
                </button>
                {/* ⚠️ Sem o cardápio, a venda entra e o CMV teórico é ZERO: a
                    receita aparece, o CMV real aparece, e a variância não tem
                    com o que comparar. O botão fica ao lado do de buscar
                    porque é a outra metade do mesmo trabalho. */}
                <button
                  className="btn btn-secundario"
                  type="button"
                  onClick={importarCardapio}
                  aria-busy={ocupado} disabled={ocupado}
                  title="Traz os itens do cardápio e liga aos pratos daqui"
                >
                  Importar cardápio
                </button>
                <button
                  className="btn btn-secundario"
                  type="button"
                  id="pdv-completar-pagamentos"
                  onClick={completarPagamentos}
                  aria-busy={ocupado} disabled={ocupado}
                  title="Relê o PDV e grava como cada venda já importada foi paga"
                >
                  Completar formas de pagamento
                </button>
              </>
            )}
          </div>
        </form>

        {/* 🔑 A lista vem do `filial/get` do PDV. Cada loja daqui leva SÓ o
            próprio código: o mesmo código em duas lojas soma a mesma venda nas
            duas, e o preço vem da primeira filial do campo. */}
        {filiaisDaConta && (
          <section id="pdv-filiais-da-conta" className="flex flex-col gap-2">
            <h3 className="text-[14px] font-semibold">Filiais da conta do PDV</h3>
            {filiaisDaConta.conta_da_loja && (
              <p className="text-[13px] text-suave">
                Esta loja ainda não tem credencial; a consulta usou a conta de{" "}
                <b>{filiaisDaConta.conta_da_loja}</b>.
              </p>
            )}
            {filiaisDaConta.modo !== "real" && (
              <Aviso tipo="info">
                Modo simulado: a lista abaixo é de demonstração, não da conta real.
              </Aviso>
            )}
            {filiaisDaConta.filiais.length === 0 ? (
              <p className="text-[13px] text-suave">A conta não devolveu nenhuma filial.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="tabela w-full text-[13px]">
                  <thead>
                    <tr>
                      <th className="text-left">Código</th>
                      <th className="text-left">Filial no PDV</th>
                      <th className="text-left">CNPJ</th>
                      <th className="text-left">Loja daqui (pelo CNPJ)</th>
                      <th className="text-left">Já está em</th>
                      {podeConfigurar && <th />}
                    </tr>
                  </thead>
                  <tbody>
                    {filiaisDaConta.filiais.map((f) => (
                      <tr key={f.codigo}>
                        <td className="mono font-semibold">{f.codigo}</td>
                        <td>
                          {f.nome ?? "—"}
                          {f.cidade && <span className="text-suave"> · {f.cidade}</span>}
                        </td>
                        <td className="mono">{f.cnpj ?? "—"}</td>
                        <td>{f.loja_do_cnpj ?? <span className="text-suave">nenhuma</span>}</td>
                        <td>
                          {f.usada_em.length ? (
                            f.usada_em.join(", ")
                          ) : (
                            <span className="text-suave">nenhuma loja</span>
                          )}
                        </td>
                        {podeConfigurar && (
                          <td className="text-right">
                            <button
                              className="btn btn-secundario btn-pequeno"
                              type="button"
                              onClick={() => setForm({ ...form, filiais: f.codigo })}
                              title="Põe este código no campo Filiais (falta Salvar)"
                            >
                              Usar nesta loja
                            </button>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <p className="text-[13px] text-suave">
              Cada loja leva só o próprio código no campo Filiais. O mesmo código em duas lojas
              soma a mesma venda nas duas. Depois de escolher, clique em Salvar.
            </p>
          </section>
        )}

        {cfg.configurada && <RevisarCanceladosPdv />}

        {/* ⚠️ O resultado do último teste fica GRAVADO. Quem configurou fecha a
            tela, e a próxima pessoa precisa ver que a última tentativa não
            passou — sem isso, "configurada" pareceria "funcionando". */}
        {cfg.ultimo_status && (
          <p className="text-[13px] text-suave">
            Último teste: <b>{cfg.ultimo_status === "OK" ? "passou" : "falhou"}</b>
            {cfg.ultima_mensagem ? ` — ${cfg.ultima_mensagem}` : ""}
          </p>
        )}
      </div>
    </Cartao>
  );
}
