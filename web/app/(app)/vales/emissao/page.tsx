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
import EscolhaDeLojas from "@/components/escolha-de-lojas";
import BotaoExportar from "@/components/exportar";
import { Paginacao, usePaginacao } from "@/components/paginacao";
import { Aviso, Campo, CampoMoeda, Carregando, Etiqueta, Modal, Vazio } from "@/components/ui";
import { corDaLoja } from "@/lib/escopo";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { moedaParaNumero, numeroParaMoeda, reais } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import * as emissao from "@/lib/vales-emissao";
import CadastrarValeAntigo from "./vale-antigo";
import CobrarPagamento from "./cobrar-pagamento";

const frase = (e: unknown) => (e instanceof Error ? e.message : "Não foi possível concluir.");
const dia = (d: string) => new Date(d + "T12:00").toLocaleDateString("pt-BR");
const momento = (d: string) => new Date(d).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
/** "47999105033" → "(47) 99910-5033". */
const telefoneNaTela = (t: string) => {
  const d = t.replace(/\D/g, "");
  return d.length === 11 ? `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`
    : d.length === 10 ? `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}` : t;
};
/** O título das janelas: modelo, valor e, se houver, quem presenteia (opcional desde 02/12/2026). */
const resumo = (v: emissao.Vale) => [v.modelo, reais(v.valor), v.presenteia].filter(Boolean).join(" · ");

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
  const [telefone, setTelefone] = useState("");
  // 🔑 199 (08/12/2026, pedido do dono): o cliente quer o cartão físico ou online?
  const [cartao, setCartao] = useState<"FISICO" | "ONLINE" | "">("");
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
      aoGravar(await emissao.emitir({
        id_modelo: idModelo, valor, presenteia: presenteia.trim() || null, recebe: recebe.trim() || null,
        telefone: telefone.trim() || null, cartao: cartao as "FISICO" | "ONLINE", chave,
      }));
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
                  {modelo.valores.map((v, i) => {
                    const p = modelo.precos?.[i] ?? v;
                    return (
                      <button key={v} type="button" data-valor={v} aria-pressed={valor === v} onClick={() => setValor(v)}
                              className={`btn ${valor === v ? "btn-primario" : "btn-secundario"} flex-col !gap-0 leading-tight`}>
                        {reais(v)}
                        {p < v && <span className="text-[12px] font-normal opacity-90">paga {reais(p)}</span>}
                      </button>
                    );
                  })}
                </div>
                <span className="dica-campo">
                  Vale por {modelo.validade_meses} {modelo.validade_meses === 1 ? "mês" : "meses"} depois da
                  confirmação do pagamento.
                  {modelo.desconto_tipo && modelo.desconto && (
                    <> Com desconto de {modelo.desconto_tipo === "PERCENTUAL"
                      ? `${String(modelo.desconto).replace(".", ",")}%` : reais(modelo.desconto)} na venda.</>
                  )}
                </span>
              </div>
            )}
            <Campo rotulo="Quem presenteia" opcional>
              <input className="campo" id="emitir-presenteia" value={presenteia} maxLength={80}
                     autoComplete="off" onChange={(e) => setPresenteia(e.target.value)} />
            </Campo>
            <Campo rotulo="Quem irá receber" opcional>
              <input className="campo" id="emitir-recebe" value={recebe} maxLength={80} autoComplete="off"
                     onChange={(e) => setRecebe(e.target.value)} />
            </Campo>
            <Campo rotulo="WhatsApp do cliente" opcional dica="Para enviar o vale pelo WhatsApp, agora ou depois.">
              <input className="campo" id="emitir-telefone" value={telefone} maxLength={20} inputMode="tel"
                     autoComplete="off" placeholder="(47) 99999-9999" onChange={(e) => setTelefone(e.target.value)} />
            </Campo>
            <Campo rotulo="O cliente quer o cartão">
              <div className="flex flex-wrap gap-2" role="radiogroup" id="emitir-cartao">
                {([["FISICO", "Físico (impresso)"], ["ONLINE", "Online (WhatsApp)"]] as const).map(([v, r]) => (
                  <button key={v} type="button" role="radio" aria-checked={cartao === v} data-cartao={v}
                          className={`btn ${cartao === v ? "btn-primario" : "btn-secundario"}`}
                          onClick={() => setCartao(v)}>
                    {r}
                  </button>
                ))}
              </div>
            </Campo>
          </>
        )}
        <Botoes aoFechar={aoFechar} ocupado={ocupado} rotulo="Emitir" id="emitir-gravar"
                travado={!modelo || !valor || !cartao} />
      </form>
    </Modal>
  );
}

function ConfirmarPagamento({ vale, aoFechar, aoGravar }: {
  vale: emissao.Vale; aoFechar: () => void; aoGravar: (v: emissao.Vale) => void;
}) {
  // 173: o vale do site foi pago por Pix (é a única forma que o site oferece).
  const [forma, setForma] = useState<emissao.FormaDePagamento | "">(vale.origem === "SITE" ? "PIX" : "");
  // 177: já vem com o preço combinado no pedido (o desconto do modelo).
  const [pago, setPago] = useState(() => numeroParaMoeda(vale.preco ?? vale.valor));
  const [cupom, setCupom] = useState("");
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const numero = moedaParaNumero(pago);

  async function gravar(e: FormEvent) {
    e.preventDefault();
    if (!forma || !numero) return;
    setErro("");
    setOcupado(true);
    try {
      aoGravar(await emissao.confirmar(vale.id, {
        forma_pagamento: forma, valor_pago: numero, cupom: forma === "PDV" ? cupom.trim() || null : null,
      }));
    } catch (x) {
      setErro(frase(x));
      setOcupado(false);
    }
  }

  return (
    <Modal titulo="Confirmar pagamento" descricao={resumo(vale)}
           aoFechar={aoFechar} largura="520px">
      <form onSubmit={gravar} className="flex flex-col gap-4">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        <Aviso tipo="info">
          Confirme só depois de ver o dinheiro na conta, na maquininha ou no caixa (ou a venda paga no PDV). O
          comprovante pode ser falso.
        </Aviso>
        {vale.origem === "SITE" && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-linha px-3 py-2 text-[13.5px]">
            <span>
              Pedido pelo site por <b>{vale.comprador}</b>. No extrato, procure a referência{" "}
              <b className="mono">{emissao.referenciaDoPix(vale.id)}</b>.
            </span>
            {vale.tem_comprovante && (
              <button type="button" className="link-acao" id="confirmar-ver-comprovante"
                      onClick={() => void emissao.abrirComprovante(vale.id).catch((x) => setErro(frase(x)))}>
                ver o comprovante
              </button>
            )}
          </div>
        )}
        <Campo rotulo="Forma de pagamento">
          <select className="campo" id="confirmar-forma" value={forma} required
                  onChange={(e) => setForma(e.target.value as emissao.FormaDePagamento)}>
            <option value="">Escolha…</option>
            {emissao.FORMAS.map((f) => <option key={f.v} value={f.v}>{f.r}</option>)}
          </select>
        </Campo>
        {forma === "PDV" && (
          <Campo rotulo="Número do cupom" opcional dica="O cupom do PDV em que o VALE-PRESENTE foi vendido. Ajuda a conferir depois.">
            <input className="campo" id="confirmar-cupom" value={cupom} maxLength={30} autoComplete="off"
                   inputMode="numeric" onChange={(e) => setCupom(e.target.value)} />
          </Campo>
        )}
        <div id="confirmar-pago">
          <span className="rotulo-campo">Valor pago</span>
          <div className="mt-1.5"><CampoMoeda valor={pago} aoMudar={setPago} /></div>
          <span className="dica-campo">
            {vale.preco < vale.valor
              ? <>Com o desconto do modelo, o cliente paga {reais(vale.preco)} por um vale de {reais(vale.valor)}.</>
              : "Em promoção, pode ser menor que o valor do vale. Maior, não."}
          </span>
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
    <Modal titulo="Cancelar vale" descricao={resumo(vale)}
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

/** O código inteiro, para o caixa copiar no cartão impresso em branco. ⚠️ Cada abertura fica na auditoria. */
function VerCodigo({ vale, aoFechar }: { vale: emissao.Vale; aoFechar: () => void }) {
  const [codigo, setCodigo] = useState("");
  const [erro, setErro] = useState("");

  useEffect(() => {
    emissao.verCodigo(vale.id).then((r) => setCodigo(r.codigo)).catch((e) => setErro(frase(e)));
  }, [vale.id]);

  return (
    <Modal titulo="Código do vale" descricao={resumo(vale)}
           aoFechar={aoFechar} largura="480px">
      <div className="flex flex-col gap-4">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        {!codigo ? (!erro && <Carregando />) : (
          <>
            <p className="mono select-all break-all text-center text-[26px] font-bold tracking-wider" id="codigo-completo">
              {codigo}
            </p>
            <p className="text-center text-[13.5px] text-suave">
              Escreva no cartão junto com o valor ({reais(vale.valor)}) e o “Usar até: {dia(vale.validade!)}”.
            </p>
            <Aviso tipo="info">Quem tem o código usa o vale. Esta consulta fica registrada na auditoria.</Aviso>
          </>
        )}
        <div className="flex justify-end">
          <button type="button" className="btn btn-secundario" onClick={aoFechar}>Fechar</button>
        </div>
      </div>
    </Modal>
  );
}

/** Cartões em branco, para preencher à mão (pedido do dono, 02/12/2026): sem código e sem data. */
function ImprimirCartoes({ aoFechar }: { aoFechar: () => void }) {
  const [modelos, setModelos] = useState<emissao.ModeloParaEmitir[] | null>(null);
  const [idModelo, setIdModelo] = useState(0);
  const [quantidade, setQuantidade] = useState(10);
  const [valor, setValor] = useState(0);
  const [folha, setFolha] = useState<emissao.FolhaDosCartoes>("A4");
  const [linhas, setLinhas] = useState(true);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => {
    emissao.modelos()
      .then((l) => { setModelos(l); if (l.length === 1) setIdModelo(l[0].id); })
      .catch((e) => setErro(frase(e)));
  }, []);
  const modelo = modelos?.find((m) => m.id === idModelo) ?? null;
  const quantidadeOk = Number.isInteger(quantidade) && quantidade >= 1 && quantidade <= 100;

  async function imprimir(e: FormEvent) {
    e.preventDefault();
    setErro("");
    setOcupado(true);
    try {
      await emissao.imprimirCartoes(idModelo, { quantidade, valor: valor || null, folha, linhas });
    } catch (x) {
      setErro(frase(x));
    } finally {
      setOcupado(false);
    }
  }

  return (
    <Modal titulo="Imprimir cartões" aoFechar={aoFechar} largura="560px"
           descricao="Cartões para preencher à mão. O código não sai impresso: emita o vale, confirme o pagamento e copie o código no cartão.">
      <form onSubmit={imprimir} className="flex flex-col gap-4">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        {!modelos ? (!erro && <Carregando />) : !modelos.length ? (
          <Aviso tipo="info">
            Nenhum modelo pronto. No Cadastro, o modelo precisa estar em vigência e ter valores, imagem e o
            Código na arte.
          </Aviso>
        ) : (
          <>
            <Campo rotulo="Modelo">
              <select className="campo" id="cartoes-modelo" value={idModelo || ""} required
                      onChange={(e) => { setIdModelo(Number(e.target.value)); setValor(0); }}>
                <option value="">Escolha…</option>
                {modelos.map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
              </select>
            </Campo>
            {modelo && (
              <div role="group" aria-label="valor impresso">
                <span className="rotulo-campo">Valor</span>
                <div className="mt-1.5 flex flex-wrap gap-2">
                  <button type="button" data-cartao-valor="0" aria-pressed={!valor} onClick={() => setValor(0)}
                          className={`btn ${!valor ? "btn-primario" : "btn-secundario"}`}>Em branco</button>
                  {modelo.valores.map((v) => (
                    <button key={v} type="button" data-cartao-valor={v} aria-pressed={valor === v} onClick={() => setValor(v)}
                            className={`btn ${valor === v ? "btn-primario" : "btn-secundario"}`}>
                      {reais(v)}
                    </button>
                  ))}
                </div>
                <span className="dica-campo">Em branco, o valor é escrito à mão; com um valor, ele já sai impresso.</span>
              </div>
            )}
            <div className="grid gap-3 sm:grid-cols-2">
              <Campo rotulo="Quantidade" dica="De 1 a 100.">
                <input className="campo" id="cartoes-quantidade" type="number" min={1} max={100} step={1}
                       value={quantidade || ""} onChange={(e) => setQuantidade(Number(e.target.value))} />
              </Campo>
              <Campo rotulo="Folha">
                <select className="campo" id="cartoes-folha" value={folha}
                        onChange={(e) => setFolha(e.target.value as emissao.FolhaDosCartoes)}>
                  <option value="A4">Vários por folha A4, para cortar</option>
                  <option value="CARTAO">Um por folha, no tamanho do cartão</option>
                </select>
              </Campo>
            </div>
            <label className="flex items-center gap-2">
              <input type="checkbox" id="cartoes-linhas" checked={linhas} onChange={(e) => setLinhas(e.target.checked)} />
              Linha para escrever nos espaços em branco
            </label>
          </>
        )}
        <Botoes aoFechar={aoFechar} ocupado={ocupado} rotulo="Imprimir" id="cartoes-imprimir"
                travado={!modelo || !quantidadeOk} />
      </form>
    </Modal>
  );
}

/**
 * O vale pelo WhatsApp do celular da loja (pedido do dono, 02/12/2026): a conversa é lá, e o sistema
 * só entrega o PDF. No celular, o compartilhar já leva o arquivo ao WhatsApp Business. No computador,
 * o PDF é salvo e a conversa abre, e a pessoa anexa e marca como enviado.
 * ⚠️ O PDF é buscado ao abrir a janela: no iPhone, o compartilhar só abre se for chamado direto do toque.
 */
function EnviarPeloWhatsapp({ vale, aoFechar, aoGravar }: {
  vale: emissao.Vale; aoFechar: () => void; aoGravar: (v: emissao.Vale) => void;
}) {
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [telefone, setTelefone] = useState(vale.telefone ? telefoneNaTela(vale.telefone) : "");
  const [texto, setTexto] = useState(() => emissao.mensagemDoVale(vale, dia));
  const [aberto, setAberto] = useState(false);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => {
    emissao.pdfParaEnviar(vale.id).then(setArquivo).catch((e) => setErro(frase(e)));
  }, [vale.id]);
  const compartilha = emissao.podeCompartilharArquivo(arquivo);

  async function registrar() {
    setErro("");
    setOcupado(true);
    try {
      aoGravar(await emissao.registrarEnvio(vale.id, telefone.trim() || null));
    } catch (x) {
      setErro(frase(x));
      setOcupado(false);
    }
  }

  async function compartilhar() {
    if (!arquivo) return;
    setErro("");
    try {
      await navigator.share({ files: [arquivo], text: texto });
    } catch (x) {
      // Fechar o compartilhar sem escolher ninguém não é erro, e não conta como enviado.
      if (x instanceof DOMException && x.name === "AbortError") return;
      setErro("O celular não conseguiu compartilhar. Use “Salvar o PDF e abrir a conversa”.");
      return;
    }
    await registrar();
  }

  function salvarEAbrir() {
    if (!arquivo) return;
    // ⚠️ A conversa abre ANTES de qualquer espera: depois, o navegador a trata como popup.
    window.open(emissao.linkDaConversa(telefone, texto), "_blank", "noopener");
    const url = URL.createObjectURL(arquivo);
    const a = document.createElement("a");
    a.href = url;
    a.download = arquivo.name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
    setAberto(true);
  }

  return (
    <Modal titulo="Enviar pelo WhatsApp" descricao={resumo(vale)} aoFechar={aoFechar} largura="560px">
      <div className="flex flex-col gap-4">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        <Campo rotulo="WhatsApp do cliente" opcional dica="Com DDD. Fica guardado no vale.">
          <input className="campo" id="whatsapp-telefone" value={telefone} maxLength={20} inputMode="tel"
                 autoComplete="off" placeholder="(47) 99999-9999" onChange={(e) => setTelefone(e.target.value)} />
        </Campo>
        <Campo rotulo="Mensagem">
          <textarea className="campo min-h-[96px]" id="whatsapp-texto" value={texto} maxLength={600}
                    onChange={(e) => setTexto(e.target.value)} />
        </Campo>
        <Aviso tipo="info">
          O PDF leva o código do vale: quem o recebe pode usá-lo. Confira o contato antes de enviar.
        </Aviso>
        {!arquivo && !erro && <Carregando />}
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className="btn btn-secundario" onClick={aoFechar}>Voltar</button>
          {aberto ? (
            <button type="button" className="btn btn-primario" id="whatsapp-marcar" disabled={ocupado} onClick={() => void registrar()}>
              {ocupado ? "Gravando…" : "Já enviei: marcar como enviado"}
            </button>
          ) : (
            <>
              <button type="button" className={`btn ${compartilha ? "btn-secundario" : "btn-primario"}`} id="whatsapp-abrir"
                      disabled={!arquivo || ocupado} onClick={salvarEAbrir}>
                Salvar o PDF e abrir a conversa
              </button>
              {compartilha && (
                <button type="button" className="btn btn-primario" id="whatsapp-compartilhar" disabled={ocupado}
                        onClick={() => void compartilhar()}>
                  {ocupado ? "Gravando…" : "Compartilhar no WhatsApp"}
                </button>
              )}
            </>
          )}
        </div>
      </div>
    </Modal>
  );
}

type Janela = { qual: "novo" | "cartoes" | "antigo" }
  | { qual: "confirmar" | "cancelar" | "codigo" | "whatsapp" | "cobrar"; vale: emissao.Vale };

export default function PaginaEmissao() {
  const { pode, eu, unidade } = useSessao();
  const podeEmitir = pode("vales.emitir");
  const podeConfirmar = pode("vales.confirmar");
  // Chave à parte, configurável em Permissões (pedido do dono, 02/12/2026).
  const podeVerCodigo = pode("vales.ver_codigo");
  const [lista, setLista] = useState<emissao.Vale[] | null>(null);
  const [situacao, setSituacao] = useState("");
  const [origem, setOrigem] = useState("");
  // 🔑 (09/12/2026, pedido do dono) Físico, online ou não informado (vale de antes da pergunta, 199).
  const [cartao, setCartao] = useState("");
  const [busca, setBusca] = useState("");
  // 🔑 (09/12/2026, pedido do dono) Ver os vales de outra loja ou da rede sem trocar o seletor. Emitir e cadastrar
  // continuam na loja do seletor; confirmar, cobrar, cancelar e imprimir um vale agem na loja DO VALE (a API confere).
  const [lojas, setLojas] = useEstadoNaUrl<string>("lojas", "", { atraso: 0 });
  const [erro, setErro] = useState("");
  const [ok, setOk] = useState("");
  const [janela, setJanela] = useState<Janela | null>(null);
  const [imprimindo, setImprimindo] = useState(0);
  const pag = usePaginacao("vales-emissao", { filtros: [situacao, origem, cartao, busca, lojas] });
  // O alerta "vale do site com comprovante" chega com ?situacao=AGUARDANDO.
  useEffect(() => {
    const s = new URLSearchParams(window.location.search).get("situacao");
    if (s && s in emissao.ROTULO_SITUACAO) setSituacao(s);
  }, []);
  const pedido = useRef(0);

  const carregar = useCallback(async () => {
    if (!pag.pronto) return;
    // ⚠️ Só a resposta do ÚLTIMO pedido vale: a de um filtro antigo, atrasada, não volta por cima.
    const este = ++pedido.current;
    try {
      const r = await emissao.listar(pag.parametros, { situacao, busca, origem, cartao, lojas });
      if (este !== pedido.current) return;
      setLista(r.itens);
      pag.setTotal(r.total);
      setErro("");
    } catch (e) {
      if (este === pedido.current) setErro(frase(e));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, situacao, origem, cartao, busca, lojas, pag.offset, pag.porPagina]);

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
        acoes={(
          <div className="flex flex-wrap gap-2">
            {/* 173: o relatório dos vales emitidos e usados (aparece só com `vales.relatorio`). */}
            <BotaoExportar relatorio="vales" rotulo="Relatório"
                           iniciais={{ ...(situacao ? { situacao_vale: [situacao] } : {}), lojas }} />
            {/* 177: os vales vendidos antes do sistema (Administrador e Gerente). */}
            {pode("vales.antigos") && (
              <button type="button" className="btn btn-secundario" id="cadastrar-antigo"
                      onClick={() => { setOk(""); setJanela({ qual: "antigo" }); }}>
                Cadastrar vale antigo
              </button>
            )}
            {podeEmitir && <>
            <button type="button" className="btn btn-secundario" id="imprimir-cartoes"
                    onClick={() => { setOk(""); setJanela({ qual: "cartoes" }); }}>
              Imprimir cartões
            </button>
            <button type="button" className="btn btn-primario" id="emitir-vale"
                    onClick={() => { setOk(""); setJanela({ qual: "novo" }); }}>
              Emitir vale
            </button>
            </>}
          </div>
        )}
      />
      <EscolhaDeLojas valor={lojas} aoMudar={setLojas} />
      <div className="grid gap-3 sm:grid-cols-[240px_160px_180px_minmax(0,360px)]">
        <Campo rotulo="Situação">
          <select className="campo" id="filtro-situacao" value={situacao} onChange={(e) => setSituacao(e.target.value)}>
            <option value="">Todas</option>
            {(Object.keys(emissao.ROTULO_SITUACAO) as emissao.SituacaoDoVale[]).map((s) => (
              <option key={s} value={s}>{emissao.ROTULO_SITUACAO[s]}</option>
            ))}
          </select>
        </Campo>
        <Campo rotulo="Origem">
          <select className="campo" id="filtro-origem" value={origem} onChange={(e) => setOrigem(e.target.value)}>
            <option value="">Todas</option>
            <option value="BALCAO">Balcão</option>
            <option value="SITE">Pelo site</option>
            <option value="ANTIGO">Antes do sistema</option>
          </select>
        </Campo>
        <Campo rotulo="Cartão">
          <select className="campo" id="filtro-cartao" value={cartao} onChange={(e) => setCartao(e.target.value)}>
            <option value="">Todos</option>
            <option value="FISICO">Físico (impresso)</option>
            <option value="ONLINE">Online (WhatsApp)</option>
            <option value="NENHUM">Não informado</option>
          </select>
        </Campo>
        <Campo rotulo="Buscar">
          <input className="campo" id="filtro-busca" value={busca} maxLength={120} placeholder="Nome, modelo, cupom ou telefone"
                 onChange={(e) => setBusca(e.target.value)} />
        </Campo>
      </div>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {ok && <Aviso tipo="ok">{ok}</Aviso>}

      {!lista ? (!erro && <Carregando />) : !lista.length ? (
        <Vazio>{situacao || busca || origem || cartao ? "Nenhum vale com esse filtro." : "Nenhum vale emitido ainda."}</Vazio>
      ) : (
        <ul className="grid gap-4 lg:grid-cols-2" aria-label="vales emitidos">
          {lista.map((v) => (
            <li key={v.id} className="cartao flex flex-col gap-3 p-5" data-emitido={v.id} data-situacao={v.situacao}
                data-origem={v.origem}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <span className="text-[20px] font-bold tracking-tight">{reais(v.valor)}</span>
                <span className="flex flex-wrap gap-1.5">
                {/* 🔑 (09/12/2026) A loja do vale, quando a lista mostra outra loja ou a rede. */}
                {lojas && (
                  <span className="etiqueta-loja" data-vale-loja={v.id_unidade}
                        style={{ borderColor: corDaLoja(v.id_unidade, eu?.unidades ?? []).forte,
                                 color: corDaLoja(v.id_unidade, eu?.unidades ?? []).forte }}>
                    {v.loja}{v.id_unidade !== unidade ? "" : " (atual)"}
                  </span>
                )}
                {v.origem === "SITE" && <Etiqueta cor="neutro">pelo site</Etiqueta>}
                {v.origem === "ANTIGO" && <Etiqueta cor="neutro">antes do sistema</Etiqueta>}
                <Etiqueta cor={v.situacao === "CANCELADO" ? "neutro" : v.situacao === "ATIVO" && !v.vencido ? "erva" : "alerta"}>
                  {v.vencido ? "vencido" : emissao.ROTULO_SITUACAO[v.situacao]}
                </Etiqueta>
                </span>
              </div>
              {/* 🔑 (09/12/2026, pedido do dono) A forma de envio na capa: é o que diz se a casa imprime e
                  entrega o cartão ou manda pelo WhatsApp. Sem ela (antes da 199 ou à mão), "não informado". */}
              <p className="text-[14px] font-semibold" data-forma-envio={v.cartao ?? "NENHUM"}>
                {v.cartao === "FISICO" ? <>Cartão físico <span className="font-normal text-suave">· a casa imprime e entrega</span></>
                  : v.cartao === "ONLINE" ? <>Cartão online <span className="font-normal text-suave">· vai pelo WhatsApp</span></>
                  : <span className="font-normal text-suave">Forma de envio não informada</span>}
              </p>
              <p className="break-words">
                {v.presenteia ?? <span className="text-suave">Sem nome de quem presenteia</span>}
                {v.recebe && <> <span className="text-suave">para</span> {v.recebe}</>}
              </p>
              <p className="text-[13.5px] text-suave">
                {v.origem === "SITE"
                  ? <>{v.modelo} · pedido pelo site em {momento(v.criado_em)} por {v.comprador}</>
                  : v.origem === "ANTIGO"
                    ? <>{v.modelo} · vendido em {dia(v.vendido_em!)}, antes do sistema · cadastrado em{" "}
                      {momento(v.criado_em)} por {v.criado_por}</>
                    : <>{v.modelo} · emitido em {momento(v.criado_em)} por {v.criado_por}</>}
              </p>
              {v.origem === "SITE" && v.situacao === "AGUARDANDO" && (
                <p className="text-[13.5px]" data-comprovante={v.tem_comprovante ? "sim" : "nao"}>
                  {v.tem_comprovante ? (
                    <>
                      <span className="font-semibold text-alerta">Comprovante enviado em {momento(v.comprovante_em!)}</span>
                      {" · "}
                      <button type="button" className="link-acao" data-acao="comprovante"
                              onClick={() => void emissao.abrirComprovante(v.id).catch((e) => setErro(frase(e)))}>
                        ver o comprovante
                      </button>
                    </>
                  ) : (
                    <span className="text-suave">Esperando o Pix e o comprovante do cliente</span>
                  )}
                  {v.telefone && <span className="text-suave"> · WhatsApp {telefoneNaTela(v.telefone)}</span>}
                  <span className="text-suave"> · referência <span className="mono">{emissao.referenciaDoPix(v.id)}</span></span>
                </p>
              )}
              {v.situacao === "ATIVO" && (
                <p className="text-[13.5px] text-suave">
                  Código terminado em <b className="mono">{v.codigo_final}</b> · usar até {dia(v.validade!)}
                  {v.saldo !== null && v.saldo !== v.valor && <> · <b data-saldo>saldo {reais(v.saldo)}</b></>} · pago{" "}
                  {reais(v.valor_pago)}{v.forma_pagamento === "ANTERIOR" ? " antes do sistema"
                    : <> em {emissao.FORMAS.find((f) => f.v === v.forma_pagamento)?.r}</>}
                  {v.cupom && <> (cupom {v.cupom})</>}
                  {v.forma_pagamento !== "ANTERIOR" && <>, confirmado por {v.confirmado_por}</>}
                  {v.origem === "ANTIGO" && v.motivo && <> · {v.motivo}</>}
                </p>
              )}
              {/* 🔑 (03/12/2026, pedido do dono) Depois de aprovado, o comprovante que o cliente anexou no site
                  continua à vista no vale comprado — para conferir depois. */}
              {v.situacao !== "AGUARDANDO" && v.tem_comprovante && (
                <p className="text-[13.5px] text-suave" data-comprovante-pago>
                  Comprovante do Pix enviado pelo cliente em {momento(v.comprovante_em!)} ·{" "}
                  <button type="button" className="link-acao" data-acao="comprovante"
                          onClick={() => void emissao.abrirComprovante(v.id).catch((e) => setErro(frase(e)))}>
                    ver o comprovante
                  </button>
                </p>
              )}
              {v.situacao === "ATIVO" && (v.telefone || v.enviado_em) && (
                <p className="text-[13.5px] text-suave" data-envio>
                  {v.telefone && <>WhatsApp {telefoneNaTela(v.telefone)}</>}
                  {v.telefone && " · "}
                  {v.enviado_em
                    ? <>enviado pelo WhatsApp em {momento(v.enviado_em)} por {v.enviado_por}</>
                    : <span className="text-alerta">ainda não enviado</span>}
                </p>
              )}
              {v.situacao === "CANCELADO" && <p className="break-words text-[13.5px] text-suave">Motivo: {v.motivo}</p>}
              <div className="mt-auto flex flex-wrap justify-end gap-2">
                {v.situacao === "AGUARDANDO" && podeEmitir && (
                  <button type="button" className="btn btn-secundario" data-acao="cancelar"
                          onClick={() => { setOk(""); setJanela({ qual: "cancelar", vale: v }); }}>Cancelar vale</button>
                )}
                {/* 🔑 (08/12/2026, pedido do dono) O lembrete do pagamento, à mão, pelo WhatsApp da loja. */}
                {v.situacao === "AGUARDANDO" && podeEmitir && (
                  <button type="button" className="btn btn-secundario" data-acao="cobrar"
                          onClick={() => { setOk(""); setJanela({ qual: "cobrar", vale: v }); }}>Cobrar o pagamento</button>
                )}
                {v.situacao === "AGUARDANDO" && podeConfirmar && (
                  <button type="button" className="btn btn-primario" data-acao="confirmar"
                          onClick={() => { setOk(""); setJanela({ qual: "confirmar", vale: v }); }}>Confirmar pagamento</button>
                )}
                {v.situacao === "ATIVO" && podeVerCodigo && (
                  <button type="button" className="btn btn-secundario" data-acao="ver-codigo"
                          onClick={() => { setOk(""); setJanela({ qual: "codigo", vale: v }); }}>Ver código</button>
                )}
                {v.situacao === "ATIVO" && podeEmitir && (
                  <button type="button" className="btn btn-secundario" data-acao="imprimir" disabled={imprimindo === v.id}
                          onClick={() => void imprimir(v)}>{imprimindo === v.id ? "Abrindo…" : "Imprimir"}</button>
                )}
                {v.situacao === "ATIVO" && podeEmitir && (
                  <button type="button" className="btn btn-primario" data-acao="whatsapp"
                          onClick={() => { setOk(""); setJanela({ qual: "whatsapp", vale: v }); }}>
                    {v.enviado_em ? "Enviar de novo" : "Enviar pelo WhatsApp"}
                  </button>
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
                            aoGravar={() => gravou("Pagamento confirmado. O vale já pode ser impresso ou enviado pelo WhatsApp.")} />
      )}
      {janela?.qual === "codigo" && <VerCodigo vale={janela.vale} aoFechar={() => setJanela(null)} />}
      {janela?.qual === "whatsapp" && (
        <EnviarPeloWhatsapp vale={janela.vale} aoFechar={() => setJanela(null)}
                            aoGravar={() => gravou("Envio registrado.")} />
      )}
      {janela?.qual === "cobrar" && (
        <CobrarPagamento vale={janela.vale} descricao={resumo(janela.vale)} telefoneNaTela={telefoneNaTela}
                         aoFechar={() => setJanela(null)}
                         aoAbrir={() => { setJanela(null); setOk("Conversa aberta no WhatsApp. Envie a mensagem por lá."); }} />
      )}
      {janela?.qual === "cartoes" && <ImprimirCartoes aoFechar={() => setJanela(null)} />}
      {janela?.qual === "antigo" && (
        <CadastrarValeAntigo aoFechar={() => setJanela(null)}
                             aoGravar={(v, outro) => {
                               setOk(`Vale antigo cadastrado (código terminado em ${v.codigo_final}).`);
                               void carregar();
                               if (!outro) setJanela(null);
                             }} />
      )}
      {janela?.qual === "cancelar" && (
        <CancelarVale vale={janela.vale} aoFechar={() => setJanela(null)} aoGravar={() => gravou("Vale cancelado.")} />
      )}
    </div>
  );
}
