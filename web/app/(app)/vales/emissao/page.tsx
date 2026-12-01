"use client";

/**
 * Portal de Clientes → Vales → Emissão: o pedido, o pagamento conferido e a impressão.
 *
 * 🔑 **Regras do dono (01/12/2026):** valor só da lista do modelo, e o vale só vale depois do
 * pagamento confirmado: antes disso não tem código nem impressão.
 * ⚠️ A lista mostra só o fim do código, que vale dinheiro. Ele inteiro sai no papel.
 */

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import CabecalhoTela from "@/components/cabecalho-tela";
import { Paginacao, usePaginacao } from "@/components/paginacao";
import { Aviso, Campo, CampoMoeda, Carregando, Etiqueta, Modal, Vazio } from "@/components/ui";
import { moedaParaNumero, numeroParaMoeda, reais } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import * as emissao from "@/lib/vales-emissao";

const frase = (e: unknown) => (e instanceof Error ? e.message : "Não foi possível concluir.");
const dia = (d: string) => new Date(d + "T12:00").toLocaleDateString("pt-BR");
const momento = (d: string) => new Date(d).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });

function Botoes({ aoFechar, ocupado, rotulo, id, travado = false }: {
  aoFechar: () => void; ocupado: boolean; rotulo: string; id: string; travado?: boolean;
}) {
  return (
    <div className="flex flex-wrap justify-end gap-2">
      <button type="button" className="btn btn-secundario" onClick={aoFechar}>Voltar</button>
      <button className="btn btn-primario" id={id} disabled={ocupado || travado}>{ocupado ? "Gravando…" : rotulo}</button>
    </div>
  );
}

function NovoVale({ aoFechar, aoGravar }: { aoFechar: () => void; aoGravar: (v: emissao.Vale) => void }) {
  const [modelos, setModelos] = useState<emissao.ModeloParaEmitir[] | null>(null);
  const [idModelo, setIdModelo] = useState(0);
  const [valor, setValor] = useState(0);
  const [presenteia, setPresenteia] = useState("");
  const [recebe, setRecebe] = useState("");
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);
  // 🔑 A mesma chave enquanto a janela está aberta: tentar de novo não cria outro vale.
  const [chave] = useState(emissao.novaChave);

  useEffect(() => {
    emissao.modelos()
      .then((l) => { setModelos(l); if (l.length === 1) setIdModelo(l[0].id); })
      .catch((e) => setErro(frase(e)));
  }, []);
  const modelo = modelos?.find((m) => m.id === idModelo) ?? null;

  async function gravar(e: FormEvent) {
    e.preventDefault();
    setErro("");
    setOcupado(true);
    try {
      aoGravar(await emissao.emitir({ id_modelo: idModelo, valor, presenteia, recebe: recebe.trim() || null, chave }));
    } catch (x) {
      setErro(frase(x));
      setOcupado(false);
    }
  }

  return (
    <Modal titulo="Emitir vale" descricao="O código só é gerado depois que o pagamento for confirmado."
           aoFechar={aoFechar} largura="560px">
      <form onSubmit={gravar} className="flex flex-col gap-4">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        {!modelos ? (!erro && <Carregando />) : !modelos.length ? (
          <Aviso tipo="info">
            Nenhum modelo pronto. No Cadastro, o modelo precisa estar em vigência e ter valores, imagem e o
            Código na arte.
          </Aviso>
        ) : (
          <>
            <Campo rotulo="Modelo">
              <select className="campo" id="emitir-modelo" value={idModelo || ""} required
                      onChange={(e) => { setIdModelo(Number(e.target.value)); setValor(0); }}>
                <option value="">Escolha…</option>
                {modelos.map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
              </select>
            </Campo>
            {modelo && (
              <div role="group" aria-label="valor do vale">
                <span className="rotulo-campo">Valor</span>
                <div className="mt-1.5 flex flex-wrap gap-2">
                  {modelo.valores.map((v) => (
                    <button key={v} type="button" data-valor={v} aria-pressed={valor === v} onClick={() => setValor(v)}
                            className={`btn ${valor === v ? "btn-primario" : "btn-secundario"}`}>
                      {reais(v)}
                    </button>
                  ))}
                </div>
                <span className="dica-campo">
                  Vale por {modelo.validade_meses} {modelo.validade_meses === 1 ? "mês" : "meses"} depois da
                  confirmação do pagamento.
                </span>
              </div>
            )}
            <Campo rotulo="Quem presenteia">
              <input className="campo" id="emitir-presenteia" value={presenteia} required minLength={2} maxLength={80}
                     autoComplete="off" onChange={(e) => setPresenteia(e.target.value)} />
            </Campo>
            <Campo rotulo="Quem irá receber" opcional>
              <input className="campo" id="emitir-recebe" value={recebe} maxLength={80} autoComplete="off"
                     onChange={(e) => setRecebe(e.target.value)} />
            </Campo>
          </>
        )}
        <Botoes aoFechar={aoFechar} ocupado={ocupado} rotulo="Emitir" id="emitir-gravar" travado={!modelo || !valor} />
      </form>
    </Modal>
  );
}

function ConfirmarPagamento({ vale, aoFechar, aoGravar }: {
  vale: emissao.Vale; aoFechar: () => void; aoGravar: (v: emissao.Vale) => void;
}) {
  const [forma, setForma] = useState<emissao.FormaDePagamento | "">("");
  const [pago, setPago] = useState(() => numeroParaMoeda(vale.valor));
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const numero = moedaParaNumero(pago);

  async function gravar(e: FormEvent) {
    e.preventDefault();
    if (!forma || !numero) return;
    setErro("");
    setOcupado(true);
    try {
      aoGravar(await emissao.confirmar(vale.id, { forma_pagamento: forma, valor_pago: numero }));
    } catch (x) {
      setErro(frase(x));
      setOcupado(false);
    }
  }

  return (
    <Modal titulo="Confirmar pagamento" descricao={`${vale.modelo} · ${reais(vale.valor)} · ${vale.presenteia}`}
           aoFechar={aoFechar} largura="520px">
      <form onSubmit={gravar} className="flex flex-col gap-4">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        <Aviso tipo="info">
          Confirme só depois de ver o dinheiro na conta, na maquininha ou no caixa. O comprovante pode ser falso.
        </Aviso>
        <Campo rotulo="Forma de pagamento">
          <select className="campo" id="confirmar-forma" value={forma} required
                  onChange={(e) => setForma(e.target.value as emissao.FormaDePagamento)}>
            <option value="">Escolha…</option>
            {emissao.FORMAS.map((f) => <option key={f.v} value={f.v}>{f.r}</option>)}
          </select>
        </Campo>
        <div id="confirmar-pago">
          <span className="rotulo-campo">Valor pago</span>
          <div className="mt-1.5"><CampoMoeda valor={pago} aoMudar={setPago} /></div>
          <span className="dica-campo">Em promoção, pode ser menor que o valor do vale. Maior, não.</span>
        </div>
        <Botoes aoFechar={aoFechar} ocupado={ocupado} rotulo="Confirmar pagamento" id="confirmar-gravar"
                travado={!forma || !numero || numero > vale.valor} />
      </form>
    </Modal>
  );
}

function CancelarVale({ vale, aoFechar, aoGravar }: {
  vale: emissao.Vale; aoFechar: () => void; aoGravar: (v: emissao.Vale) => void;
}) {
  const [motivo, setMotivo] = useState("");
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  async function gravar(e: FormEvent) {
    e.preventDefault();
    setErro("");
    setOcupado(true);
    try {
      aoGravar(await emissao.cancelar(vale.id, motivo));
    } catch (x) {
      setErro(frase(x));
      setOcupado(false);
    }
  }

  return (
    <Modal titulo="Cancelar vale" descricao={`${vale.modelo} · ${reais(vale.valor)} · ${vale.presenteia}`}
           aoFechar={aoFechar} largura="480px">
      <form onSubmit={gravar} className="flex flex-col gap-4">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        <Campo rotulo="Motivo" dica="O vale fica na lista como cancelado. Não dá para desfazer.">
          <input className="campo" id="cancelar-motivo" value={motivo} required minLength={3} maxLength={300}
                 onChange={(e) => setMotivo(e.target.value)} autoFocus />
        </Campo>
        <Botoes aoFechar={aoFechar} ocupado={ocupado} rotulo="Cancelar vale" id="cancelar-gravar" />
      </form>
    </Modal>
  );
}

type Janela = { qual: "novo" } | { qual: "confirmar" | "cancelar"; vale: emissao.Vale };

export default function PaginaEmissao() {
  const { pode } = useSessao();
  const podeEmitir = pode("vales.emitir");
  const podeConfirmar = pode("vales.confirmar");
  const [lista, setLista] = useState<emissao.Vale[] | null>(null);
  const [situacao, setSituacao] = useState("");
  const [busca, setBusca] = useState("");
  const [erro, setErro] = useState("");
  const [ok, setOk] = useState("");
  const [janela, setJanela] = useState<Janela | null>(null);
  const [imprimindo, setImprimindo] = useState(0);
  const pag = usePaginacao("vales-emissao", { filtros: [situacao, busca] });
  const pedido = useRef(0);

  const carregar = useCallback(async () => {
    if (!pag.pronto) return;
    // ⚠️ Só a resposta do ÚLTIMO pedido vale: a de um filtro antigo, atrasada, não volta por cima.
    const este = ++pedido.current;
    try {
      const r = await emissao.listar(pag.parametros, { situacao, busca });
      if (este !== pedido.current) return;
      setLista(r.itens);
      pag.setTotal(r.total);
      setErro("");
    } catch (e) {
      if (este === pedido.current) setErro(frase(e));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, situacao, busca, pag.offset, pag.porPagina]);

  useEffect(() => {
    const t = setTimeout(() => void carregar(), busca ? 300 : 0);
    return () => clearTimeout(t);
  }, [carregar, busca]);

  function gravou(mensagem: string) {
    setJanela(null);
    setOk(mensagem);
    void carregar();
  }

  async function imprimir(v: emissao.Vale) {
    setErro("");
    setImprimindo(v.id);
    try {
      await emissao.imprimir(v.id);
    } catch (e) {
      setErro(frase(e));
    } finally {
      setImprimindo(0);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela
        caminho="Portal de Clientes · Vales"
        titulo={<>Emissão de vales</>}
        explica={<>Emita o vale, confirme o pagamento e imprima. O código só é gerado depois da confirmação.</>}
        acoes={podeEmitir ? (
          <button type="button" className="btn btn-primario" id="emitir-vale"
                  onClick={() => { setOk(""); setJanela({ qual: "novo" }); }}>
            Emitir vale
          </button>
        ) : undefined}
      />
      <div className="grid gap-3 sm:grid-cols-[220px_minmax(0,360px)]">
        <Campo rotulo="Situação">
          <select className="campo" id="filtro-situacao" value={situacao} onChange={(e) => setSituacao(e.target.value)}>
            <option value="">Todas</option>
            {(Object.keys(emissao.ROTULO_SITUACAO) as emissao.SituacaoDoVale[]).map((s) => (
              <option key={s} value={s}>{emissao.ROTULO_SITUACAO[s]}</option>
            ))}
          </select>
        </Campo>
        <Campo rotulo="Buscar">
          <input className="campo" id="filtro-busca" value={busca} maxLength={120} placeholder="Nome ou modelo"
                 onChange={(e) => setBusca(e.target.value)} />
        </Campo>
      </div>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {ok && <Aviso tipo="ok">{ok}</Aviso>}

      {!lista ? (!erro && <Carregando />) : !lista.length ? (
        <Vazio>{situacao || busca ? "Nenhum vale com esse filtro." : "Nenhum vale emitido ainda."}</Vazio>
      ) : (
        <ul className="grid gap-4 lg:grid-cols-2" aria-label="vales emitidos">
          {lista.map((v) => (
            <li key={v.id} className="cartao flex flex-col gap-3 p-5" data-emitido={v.id} data-situacao={v.situacao}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <span className="text-[20px] font-bold tracking-tight">{reais(v.valor)}</span>
                <Etiqueta cor={v.situacao === "CANCELADO" ? "neutro" : v.situacao === "ATIVO" && !v.vencido ? "erva" : "alerta"}>
                  {v.vencido ? "vencido" : emissao.ROTULO_SITUACAO[v.situacao]}
                </Etiqueta>
              </div>
              <p className="break-words">
                {v.presenteia}{v.recebe && <> <span className="text-suave">para</span> {v.recebe}</>}
              </p>
              <p className="text-[13.5px] text-suave">
                {v.modelo} · emitido em {momento(v.criado_em)} por {v.criado_por}
              </p>
              {v.situacao === "ATIVO" && (
                <p className="text-[13.5px] text-suave">
                  Código terminado em <b className="mono">{v.codigo_final}</b> · vale até {dia(v.validade!)} · pago{" "}
                  {reais(v.valor_pago)} em {emissao.FORMAS.find((f) => f.v === v.forma_pagamento)?.r}, confirmado por{" "}
                  {v.confirmado_por}
                </p>
              )}
              {v.situacao === "CANCELADO" && <p className="break-words text-[13.5px] text-suave">Motivo: {v.motivo}</p>}
              <div className="mt-auto flex flex-wrap justify-end gap-2">
                {v.situacao === "AGUARDANDO" && podeEmitir && (
                  <button type="button" className="btn btn-secundario" data-acao="cancelar"
                          onClick={() => { setOk(""); setJanela({ qual: "cancelar", vale: v }); }}>Cancelar vale</button>
                )}
                {v.situacao === "AGUARDANDO" && podeConfirmar && (
                  <button type="button" className="btn btn-primario" data-acao="confirmar"
                          onClick={() => { setOk(""); setJanela({ qual: "confirmar", vale: v }); }}>Confirmar pagamento</button>
                )}
                {v.situacao === "ATIVO" && podeEmitir && (
                  <button type="button" className="btn btn-secundario" data-acao="imprimir" disabled={imprimindo === v.id}
                          onClick={() => void imprimir(v)}>{imprimindo === v.id ? "Abrindo…" : "Imprimir"}</button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
      {!!lista?.length && <Paginacao p={pag} rotulo="vales" />}

      {janela?.qual === "novo" && (
        <NovoVale aoFechar={() => setJanela(null)}
                  aoGravar={() => gravou("Vale emitido. Confirme o pagamento para gerar o código.")} />
      )}
      {janela?.qual === "confirmar" && (
        <ConfirmarPagamento vale={janela.vale} aoFechar={() => setJanela(null)}
                            aoGravar={() => gravou("Pagamento confirmado. O vale já pode ser impresso.")} />
      )}
      {janela?.qual === "cancelar" && (
        <CancelarVale vale={janela.vale} aoFechar={() => setJanela(null)} aoGravar={() => gravou("Vale cancelado.")} />
      )}
    </div>
  );
}
