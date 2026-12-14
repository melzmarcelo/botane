"use client";

/**
 * Portal de Clientes → Vales → Usar vale: o caixa digita o código, vê o saldo, dá baixa e vê o histórico.
 *
 * 🔑 **Pedido do dono (02/12/2026):** o cliente apresenta o código; o caixa confere se vale e quanto tem,
 * recebe no PDV com a forma VALE e registra aqui a baixa (total ou parcial, em um ou mais cupons), com o
 * número do cupom. Corrigir é estornar: nada se apaga.
 */

import { useEffect, useRef, useState, type FormEvent } from "react";

import CabecalhoTela from "@/components/cabecalho-tela";
import BotaoExportar from "@/components/exportar";
import { Aviso, Campo, CampoMoeda, Carregando, Etiqueta, Modal } from "@/components/ui";
import { moedaParaNumero, numeroParaMoeda, reais } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import { novaChave } from "@/lib/vales-emissao";
import * as uso from "@/lib/vales-uso";

const frase = (e: unknown) => (e instanceof Error ? e.message : "Não foi possível concluir.");
const dia = (d: string) => new Date(d + "T12:00").toLocaleDateString("pt-BR");
const momento = (d: string) => new Date(d).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });

function Estornar({ mov, aoFechar, aoGravar }: {
  mov: uso.Movimento; aoFechar: () => void; aoGravar: (f: uso.FichaDoVale) => void;
}) {
  const [motivo, setMotivo] = useState("");
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  async function gravar(e: FormEvent) {
    e.preventDefault();
    setErro("");
    setOcupado(true);
    try {
      aoGravar(await uso.estornar(mov.id, motivo));
    } catch (x) {
      setErro(frase(x));
      setOcupado(false);
    }
  }

  return (
    <Modal titulo="Estornar a baixa" descricao={`${reais(mov.valor)}${mov.cupom ? ` · cupom ${mov.cupom}` : " · sem cupom"}`} aoFechar={aoFechar} largura="480px">
      <form onSubmit={gravar} className="flex flex-col gap-4">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        <Aviso tipo="info">
          O valor volta para o saldo do vale. A baixa continua no histórico, marcada como estornada.
        </Aviso>
        <Campo rotulo="Motivo">
          <input className="campo" id="estorno-motivo" value={motivo} required minLength={3} maxLength={300} autoFocus
                 onChange={(e) => setMotivo(e.target.value)} placeholder="Ex.: valor digitado errado" />
        </Campo>
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className="btn btn-secundario" onClick={aoFechar}>Voltar</button>
          <button className="btn btn-primario" id="estorno-gravar" disabled={ocupado}>{ocupado ? "Gravando…" : "Estornar"}</button>
        </div>
      </form>
    </Modal>
  );
}

/** "Hoje" no fuso do aparelho, em AAAA-MM-DD (o mínimo do seletor de data). */
const hojeIso = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);

function AjustarValidade({ ficha, aoFechar, aoGravar }: {
  ficha: uso.FichaDoVale; aoFechar: () => void; aoGravar: (f: uso.FichaDoVale) => void;
}) {
  const [data, setData] = useState("");
  const [motivo, setMotivo] = useState("");
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  async function gravar(e: FormEvent) {
    e.preventDefault();
    setErro("");
    setOcupado(true);
    try {
      aoGravar(await uso.ajustarValidade(ficha.id, data, motivo));
    } catch (x) {
      setErro(frase(x));
      setOcupado(false);
    }
  }

  return (
    <Modal titulo="Ajustar o vencimento"
           descricao={`Hoje vence em ${ficha.validade ? dia(ficha.validade) : "—"}${ficha.vencido ? " (vencido)" : ""}`}
           aoFechar={aoFechar} largura="480px">
      <form onSubmit={gravar} className="flex flex-col gap-4">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        <Campo rotulo="Nova data de vencimento" dica="Para prorrogar, ou para reativar um vale vencido.">
          <input className="campo" id="validade-nova" type="date" required min={hojeIso()} value={data}
                 onChange={(e) => setData(e.target.value)} />
        </Campo>
        <Campo rotulo="Motivo">
          <input className="campo" id="validade-motivo" value={motivo} required minLength={3} maxLength={300}
                 onChange={(e) => setMotivo(e.target.value)} placeholder="Ex.: cliente estava viajando" />
        </Campo>
        <Aviso tipo="info">O ajuste fica registrado no vale, com a data de antes, o motivo e quem fez.</Aviso>
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className="btn btn-secundario" onClick={aoFechar}>Voltar</button>
          <button className="btn btn-primario" id="validade-gravar" disabled={ocupado || !data}>
            {ocupado ? "Gravando…" : "Ajustar"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export default function UsarVale() {
  const { pode } = useSessao();
  const podeBaixar = pode("vales.baixar");
  const podeEstornar = pode("vales.estornar");
  const podeProrrogar = pode("vales.prorrogar");
  const [ajustando, setAjustando] = useState(false);
  const [codigo, setCodigo] = useState("");
  const [ficha, setFicha] = useState<uso.FichaDoVale | null>(null);
  const [consultando, setConsultando] = useState(false);
  const [erro, setErro] = useState("");
  const [ok, setOk] = useState("");
  const [valor, setValor] = useState("");
  const [cupom, setCupom] = useState("");
  const [chave, setChave] = useState(novaChave);
  const [baixando, setBaixando] = useState(false);
  const [estornando, setEstornando] = useState<uso.Movimento | null>(null);
  const campoCodigo = useRef<HTMLInputElement>(null);

  useEffect(() => { campoCodigo.current?.focus(); }, []);

  function limparBaixa() {
    setValor("");
    setCupom("");
    setChave(novaChave());
  }

  async function consultar(e: FormEvent) {
    e.preventDefault();
    setErro("");
    setOk("");
    setFicha(null);
    setConsultando(true);
    try {
      setFicha(await uso.consultar(codigo));
      limparBaixa();
    } catch (x) {
      setErro(frase(x));
    } finally {
      setConsultando(false);
    }
  }

  const numero = moedaParaNumero(valor) ?? 0;

  async function baixar(e: FormEvent) {
    e.preventDefault();
    if (!ficha || !numero) return;
    setErro("");
    setOk("");
    setBaixando(true);
    try {
      const f = await uso.baixar(ficha.id, { valor: numero, cupom: cupom.trim() || null, chave });
      setFicha(f);
      setOk(`Baixa de ${reais(numero)} registrada${cupom.trim() ? ` (cupom ${cupom.trim()})` : ""}. Saldo: ${reais(f.saldo)}.`);
      limparBaixa();
    } catch (x) {
      setErro(frase(x));
    } finally {
      setBaixando(false);
    }
  }

  function outroVale() {
    setFicha(null);
    setCodigo("");
    setOk("");
    setErro("");
    limparBaixa();
    setTimeout(() => campoCodigo.current?.focus(), 0);
  }

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela
        caminho="Portal de Clientes · Vales"
        titulo={<>Usar vale</>}
        explica={<>Digite o código que o cliente apresentou. Confira o saldo, receba no PDV com a forma VALE e
          registre aqui a baixa (o número do cupom é opcional).</>}
        acoes={<BotaoExportar relatorio="vales" rotulo="Relatório" />}
      />

      <form onSubmit={consultar} className="cartao flex flex-wrap items-end gap-3 p-5" aria-label="consultar código">
        <Campo rotulo="Código do vale" className="min-w-0 flex-1">
          <input ref={campoCodigo} className="campo mono text-[20px] tracking-wider" id="uso-codigo" value={codigo}
                 autoComplete="off" spellCheck={false} placeholder="XXXX-XXXX-XXXX" maxLength={14}
                 onChange={(e) => setCodigo(uso.formatarCodigo(e.target.value))} />
        </Campo>
        <button className="btn btn-primario" id="uso-consultar" disabled={consultando || !uso.codigoCompleto(codigo)}>
          {consultando ? "Consultando…" : "Consultar"}
        </button>
        {ficha && <button type="button" className="btn btn-secundario" id="uso-outro" onClick={outroVale}>Outro vale</button>}
      </form>

      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {ok && <Aviso tipo="ok">{ok}</Aviso>}
      {consultando && <Carregando />}

      {ficha && (
        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_380px]">
          <section className="cartao flex flex-col gap-4 p-5" aria-label="o vale" id="uso-ficha" data-vale={ficha.id}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <span className="rotulo-campo">Saldo</span>
                <p className="text-[34px] font-bold tracking-tight" id="uso-saldo">{reais(ficha.saldo)}</p>
                <p className="text-[13.5px] text-suave">de {reais(ficha.valor)} · código terminado em <b className="mono">{ficha.codigo_final}</b></p>
              </div>
              <Etiqueta cor={ficha.pode_usar ? "erva" : "alerta"}>{ficha.pode_usar ? "pode usar" : "não pode usar"}</Etiqueta>
            </div>
            {ficha.bloqueio && <Aviso tipo="erro"><span id="uso-bloqueio">{ficha.bloqueio}</span></Aviso>}
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-[14px]">
              <dt className="text-suave">Vale</dt><dd>{ficha.modelo}</dd>
              <dt className="text-suave">Usar até</dt>
              <dd className="flex flex-wrap items-center gap-2">
                <span id="uso-validade" className={ficha.vencido ? "font-semibold text-alerta" : ""}>
                  {ficha.validade ? dia(ficha.validade) : "—"}{ficha.vencido ? " (vencido)" : ""}
                </span>
                {podeProrrogar && ficha.situacao === "ATIVO" && (
                  <button type="button" className="link-acao" id="uso-ajustar-validade"
                          onClick={() => { setOk(""); setAjustando(true); }}>ajustar vencimento</button>
                )}
              </dd>
              <dt className="text-suave">Para</dt><dd>{ficha.recebe ?? "—"}</dd>
              <dt className="text-suave">De</dt><dd>{ficha.presenteia ?? "—"}</dd>
              <dt className="text-suave">Vendido na loja</dt><dd>{ficha.loja}{ficha.origem === "SITE" ? " (pelo site)" : ficha.origem === "ANTIGO" ? " (antes do sistema)" : ""}</dd>
            </dl>
            {!!ficha.ajustes_validade.length && (
              <div className="border-t border-linha pt-3" id="uso-ajustes">
                <span className="rotulo-campo">Vencimento ajustado</span>
                <ul className="mt-1 flex flex-col gap-1 text-[13.5px] text-suave">
                  {ficha.ajustes_validade.map((a) => (
                    <li key={a.id} data-ajuste={a.id}>
                      {momento(a.criado_em)}: de {dia(a.validade_antes)} para <b className="text-tinta">{dia(a.validade_nova)}</b>
                      {" "}· {a.motivo} · {a.criado_por}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>

          {podeBaixar && ficha.pode_usar && (
            <form onSubmit={baixar} className="cartao flex flex-col gap-4 p-5" aria-label="dar baixa" id="uso-baixa">
              <h2 className="text-[17px] font-bold tracking-tight">Dar baixa</h2>
              <div>
                <span className="rotulo-campo">Valor usado</span>
                <div className="mt-1.5 flex items-center gap-2">
                  <CampoMoeda valor={valor} aoMudar={setValor} className="min-w-0 flex-1" />
                  <button type="button" className="btn btn-secundario" id="uso-tudo"
                          onClick={() => setValor(numeroParaMoeda(ficha.saldo))}>Usar tudo</button>
                </div>
                {numero > ficha.saldo && <span className="dica-campo text-alerta">Maior que o saldo ({reais(ficha.saldo)}).</span>}
              </div>
              <Campo rotulo="Número do cupom do PDV (opcional)" dica="O cupom em que o vale entrou como forma de pagamento VALE — ajuda a conferir com o PDV.">
                <input className="campo" id="uso-cupom" value={cupom} maxLength={30} autoComplete="off" inputMode="numeric"
                       onChange={(e) => setCupom(e.target.value)} />
              </Campo>
              <button className="btn btn-primario" id="uso-baixar"
                      disabled={baixando || !numero || numero > ficha.saldo}>
                {baixando ? "Gravando…" : numero ? `Dar baixa de ${reais(numero)}` : "Dar baixa"}
              </button>
            </form>
          )}

          <section className="cartao flex flex-col gap-3 p-5 lg:col-span-2" aria-label="histórico">
            <h2 className="text-[17px] font-bold tracking-tight">Histórico</h2>
            {!ficha.historico.length ? (
              <p className="text-suave" id="uso-sem-historico">Nenhuma baixa ainda: o vale está inteiro.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="tabela w-full text-[14px]" id="uso-historico">
                  <thead>
                    <tr>
                      <th className="text-left">Quando</th><th className="text-left">O quê</th>
                      <th className="text-right">Valor</th><th className="text-left">Cupom</th>
                      <th className="text-left">No PDV</th><th className="text-right">Saldo depois</th>
                      <th className="text-left">Loja · quem</th><th />
                    </tr>
                  </thead>
                  <tbody>
                    {ficha.historico.map((m) => (
                      <tr key={m.id} data-movimento={m.id} data-tipo={m.tipo} className={m.estornada ? "text-suave line-through" : ""}>
                        <td>{momento(m.criado_em)}</td>
                        <td>{m.tipo === "BAIXA" ? (m.estornada ? "baixa estornada" : "baixa") : <>estorno <span className="text-suave">({m.motivo})</span></>}</td>
                        <td className="text-right">{m.tipo === "BAIXA" ? "−" : "+"}{reais(m.valor)}</td>
                        <td>{m.cupom ?? "—"}</td>
                        <td>{m.tipo !== "BAIXA" ? "" : m.pdv_vale === null
                          ? <span className="text-suave">ainda não importado</span>
                          : <>{reais(m.pdv_vale)} em VALE</>}</td>
                        <td className="text-right">{reais(m.saldo_depois)}</td>
                        <td>{m.loja} · {m.criado_por}</td>
                        <td className="text-right">
                          {podeEstornar && m.tipo === "BAIXA" && !m.estornada && (
                            <button type="button" className="link-acao" data-acao="estornar"
                                    onClick={() => { setOk(""); setEstornando(m); }}>estornar</button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <p className="text-[13px] text-suave">
              “No PDV” mostra quanto o cupom recebeu na forma VALE, depois que a venda chega na busca do PDV.
            </p>
          </section>
        </div>
      )}

      {ajustando && ficha && (
        <AjustarValidade ficha={ficha} aoFechar={() => setAjustando(false)}
                         aoGravar={(f) => { setAjustando(false); setFicha(f); setOk(`Vencimento ajustado para ${dia(f.validade!)}.`); }} />
      )}
      {estornando && (
        <Estornar mov={estornando} aoFechar={() => setEstornando(null)}
                  aoGravar={(f) => { setEstornando(null); setFicha(f); setOk(`Baixa estornada. Saldo: ${reais(f.saldo)}.`); }} />
      )}
    </div>
  );
}
