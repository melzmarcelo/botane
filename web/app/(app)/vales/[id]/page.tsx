"use client";

/**
 * Um vale do cadastro: os dados, a imagem de fundo e as informações posicionadas sobre ela.
 *
 * 🔑 **Pedido do dono (01/12/2026)**, parte 1 dos vales. Marcar uma informação a põe na arte;
 * arrastar posiciona; "Imprimir prova" mostra no papel, com dados de exemplo e o carimbo.
 * ⚠️ A prova sai do que está GRAVADO: com alteração pendente, o botão grava antes.
 */

import { RodapeSalvar } from "@/components/rodape-salvar";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import CabecalhoTela from "@/components/cabecalho-tela";
import { Aviso, Campo, CampoMoeda, Carregando, Confirmacao, Etiqueta, SeletorDeArquivo } from "@/components/ui";
import { moedaParaNumero, reais } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import * as vales from "@/lib/vales";
import ArteDoVale, { dentro } from "./arte-do-vale";
import SeletorDeCor from "./seletor-de-cor";

const soDados = (v: vales.ValeModelo): vales.ValeModeloDados => ({
  nome: v.nome, vigencia_de: v.vigencia_de, vigencia_ate: v.vigencia_ate, ativo: v.ativo,
  largura_mm: v.largura_mm, campos: v.campos, valores: v.valores, validade_meses: v.validade_meses,
  codigo_mascara: v.codigo_mascara || vales.MASCARA_PADRAO,
  no_site: v.no_site, desconto_tipo: v.desconto_tipo, desconto: v.desconto,
});

export default function PaginaDoVale() {
  const id = Number(useParams<{ id: string }>().id);
  const router = useRouter();
  const { pode } = useSessao();
  const editavel = pode("vales.editar");

  const [vale, setVale] = useState<vales.ValeModelo | null>(null);
  const [dados, setDados] = useState<vales.ValeModeloDados | null>(null);
  const [opcoes, setOpcoes] = useState<vales.OpcaoDeCampo[]>([]);
  const [escolhido, setEscolhido] = useState<vales.NomeDoCampo | null>(null);
  const [erro, setErro] = useState("");
  const [ok, setOk] = useState("");
  const [ocupado, setOcupado] = useState("");
  const [excluindo, setExcluindo] = useState(false);
  const [novoValor, setNovoValor] = useState("");
  const [textoDesconto, setTextoDesconto] = useState("");

  const carregar = useCallback(async () => {
    try {
      const [v, o] = await Promise.all([vales.obter(id), vales.opcoesDeCampo()]);
      setVale(v);
      setDados(soDados(v));
      setTextoDesconto(v.desconto ? String(v.desconto).replace(".", ",") : "");
      setOpcoes(o);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, [id]);
  useEffect(() => { void carregar(); }, [carregar]);

  const mudou = useMemo(
    () => !!vale && !!dados && JSON.stringify(soDados(vale)) !== JSON.stringify(dados), [vale, dados]);

  // ⚠️ Fechar a aba com a arte por gravar perderia o trabalho de posicionar.
  useEffect(() => {
    if (!mudou) return;
    const segurar = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", segurar);
    return () => window.removeEventListener("beforeunload", segurar);
  }, [mudou]);

  async function fazer(oQue: string, acao: () => Promise<void>) {
    setErro("");
    setOk("");
    setOcupado(oQue);
    try {
      await acao();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível concluir.");
    } finally {
      setOcupado("");
    }
  }

  if (!vale || !dados) return erro ? <Aviso tipo="erro">{erro}</Aviso> : <Carregando />;

  const mudar = (p: Partial<vales.ValeModeloDados>) => { setOk(""); setDados((d) => d && { ...d, ...p }); };
  const mudarCampo = (nome: vales.NomeDoCampo, p: Partial<vales.CampoNaArte>) => {
    setOk("");
    setDados((d) => d && { ...d, campos: d.campos.map((c) => (c.campo === nome ? dentro({ ...c, ...p }) : c)) });
  };
  const marcar = (nome: vales.NomeDoCampo, marcado: boolean) => {
    mudar({
      campos: marcado
        ? [...dados.campos, vales.campoNovo(nome, opcoes.findIndex((o) => o.campo === nome))]
        : dados.campos.filter((c) => c.campo !== nome),
    });
    setEscolhido(marcado ? nome : null);
  };

  function incluirValor() {
    const n = moedaParaNumero(novoValor);
    if (!n || dados!.valores.length >= vales.MAXIMO_DE_VALORES) return;
    if (!dados!.valores.includes(n)) mudar({ valores: [...dados!.valores, n].sort((a, b) => a - b) });
    setNovoValor("");
  }

  async function gravar() {
    const v = await vales.salvar(id, dados!);
    setVale(v);
    setDados(soDados(v));
  }

  const campo = dados.campos.find((c) => c.campo === escolhido) ?? null;
  const rotulo = (n: vales.NomeDoCampo) => vales.ehTextoLivre(n)
    ? `Texto livre: ${dados.campos.find((c) => c.campo === n)?.texto ?? ""}`
    : opcoes.find((o) => o.campo === n)?.rotulo ?? n;
  // 🔑 03/12/2026 (pedido do dono): textos livres, quantos a arte quiser (até 9) — o "Usar até:" de antes vira um.
  const textosNaArte = dados.campos.filter((c) => vales.ehTextoLivre(c.campo));
  const proximoTexto = vales.TEXTOS_LIVRES.find((t) => !dados.campos.some((c) => c.campo === t));
  const mascaraOk = vales.sorteadosDaMascara(dados.codigo_mascara) >= 6 && vales.sorteadosDaMascara(dados.codigo_mascara) <= 20
    && /^[A-Za-z0-9 .\-/]+$/.test(dados.codigo_mascara);
  const dpi = vale.imagem_largura ? vales.pontosPorPolegada(vale.imagem_largura, dados.largura_mm || 1) : 0;
  const alturaMm = vale.imagem_largura && vale.imagem_altura
    ? Math.round((dados.largura_mm * vale.imagem_altura) / vale.imagem_largura) : 0;
  const parado = !editavel || !!ocupado;

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela
        caminho="Portal de Clientes · Vales"
        titulo={<>{vale.nome}</>}
        explica={<>Envie a imagem, marque o que aparece nela e arraste cada informação para o lugar.</>}
        acoes={
          <div className="flex flex-wrap items-center gap-2">
            <Etiqueta cor={vale.situacao === "VIGENTE" ? "erva" : vale.situacao === "INATIVO" ? "neutro" : "alerta"}>
              {vales.ROTULO_SITUACAO[vale.situacao]}
            </Etiqueta>
            <button type="button" className="btn btn-secundario" id="imprimir-prova"
                    disabled={!vale.imagem_url || !!ocupado || (mudou && !editavel)}
                    onClick={() => void fazer("prova", async () => {
                      if (mudou) await gravar();
                      await vales.imprimirProva(id);
                    })}>
              {mudou ? "Gravar e imprimir prova" : "Imprimir prova"}
            </button>
          </div>
        }
      />
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {ok && <Aviso tipo="ok">{ok}</Aviso>}

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <section className="cartao flex min-w-0 flex-col gap-4 p-5" aria-label="arte do vale">
          {vale.imagem_url ? (
            <ArteDoVale vale={vale} campos={dados.campos} opcoes={opcoes} escolhido={escolhido}
                        editavel={!parado} aoEscolher={setEscolhido}
                        aoMover={(n, x, y) => mudarCampo(n, { x, y })} />
          ) : (
            <p className="rounded-md border border-dashed border-linha p-10 text-center text-suave">
              Envie a imagem de fundo para posicionar as informações.
            </p>
          )}
          <div className="flex flex-wrap items-center gap-3">
            {editavel && (
              <SeletorDeArquivo id="imagem-do-vale" accept="image/png,image/jpeg,image/webp" arquivo={null}
                                disabled={!!ocupado} rotulo={vale.imagem_url ? "Trocar a imagem" : "Escolher a imagem"}
                                onEscolher={(f) => f && void fazer("imagem", async () => {
                                  // ⚠️ Só a arte muda: o que ainda não foi gravado na tela continua nela.
                                  setVale(await vales.enviarImagem(id, f));
                                  setOk("Imagem enviada. Confira a posição das informações.");
                                })} />
            )}
            <span className="text-[13px] text-suave">
              {ocupado === "imagem" ? "Enviando…" : "PNG, JPG ou WEBP, até 8 MB."}
            </span>
          </div>
          {!!dpi && dpi < 150 && (
            <Aviso tipo="info">
              Nesta largura, a imagem tem {dpi} pontos por polegada e pode sair sem nitidez. Use uma imagem
              maior ou diminua a largura impressa.
            </Aviso>
          )}
        </section>

        <div className="flex flex-col gap-6">
          <section className="cartao flex flex-col gap-4 p-5" aria-label="dados do vale">
            <h2 className="text-[17px] font-bold tracking-tight">Dados</h2>
            <Campo rotulo="Nome">
              <input className="campo" id="vale-nome" value={dados.nome} maxLength={120} disabled={parado}
                     onChange={(e) => mudar({ nome: e.target.value })} />
            </Campo>
            <div className="grid grid-cols-2 gap-3">
              <Campo rotulo="Vigência: de">
                <input className="campo" id="vale-de" type="date" value={dados.vigencia_de} disabled={parado}
                       onChange={(e) => mudar({ vigencia_de: e.target.value })} />
              </Campo>
              <Campo rotulo="Até" opcional>
                <input className="campo" id="vale-ate" type="date" value={dados.vigencia_ate ?? ""}
                       min={dados.vigencia_de} disabled={parado}
                       onChange={(e) => mudar({ vigencia_ate: e.target.value || null })} />
              </Campo>
            </div>
            <Campo rotulo="Largura impressa (mm)"
                   dica={alturaMm ? `A altura acompanha a imagem: ${alturaMm} mm.` : "A altura acompanha a imagem."}>
              <input className="campo" id="vale-largura" type="number" min={40} max={400} step={1}
                     value={dados.largura_mm || ""} disabled={parado}
                     onChange={(e) => mudar({ largura_mm: Number(e.target.value) })} />
            </Campo>
            <label className="flex items-center gap-2">
              <input type="checkbox" id="vale-ativo" checked={dados.ativo} disabled={parado}
                     onChange={(e) => mudar({ ativo: e.target.checked })} />
              Ativo
            </label>
          </section>

          <section className="cartao flex flex-col gap-4 p-5" aria-label="valores e validade">
            <h2 className="text-[17px] font-bold tracking-tight">Valores e validade</h2>
            {dados.valores.length ? (
              <ul className="flex flex-wrap gap-2" id="valores-do-vale">
                {dados.valores.map((v) => (
                  <li key={v} data-valor={v} className="flex items-center gap-2 rounded-md border border-linha px-3 py-1.5">
                    {reais(v)}
                    {editavel && (
                      <button type="button" className="link-acao" aria-label={`tirar ${reais(v)}`} disabled={!!ocupado}
                              onClick={() => mudar({ valores: dados.valores.filter((x) => x !== v) })}>tirar</button>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-[13.5px] text-alerta">⚠ Sem valores, este modelo não pode ser emitido.</p>
            )}
            {editavel && dados.valores.length < vales.MAXIMO_DE_VALORES && (
              <div className="flex items-center gap-2" id="incluir-valor">
                <CampoMoeda valor={novoValor} aoMudar={setNovoValor} desabilitado={!!ocupado} className="min-w-0 flex-1" />
                <button type="button" className="btn btn-secundario" disabled={!!ocupado || !moedaParaNumero(novoValor)}
                        onClick={incluirValor}>Incluir</button>
              </div>
            )}
            {/* 🔑 177 (dono, 02/12/2026): "vale-presente de 100 reais, mas pague 90,00, ou percentual". */}
            <div className="flex flex-col gap-2" id="desconto-do-vale">
              <span className="rotulo-campo">Desconto na venda</span>
              <div className="flex flex-wrap items-center gap-2">
                <div className="seg-grade" role="group" aria-label="tipo de desconto">
                  {([[null, "Sem desconto"], ["PERCENTUAL", "Em %"], ["VALOR", "Em reais"]] as const).map(([t, r]) => (
                    <button key={r} type="button" data-desconto={t ?? "NENHUM"} aria-pressed={dados.desconto_tipo === t}
                            disabled={parado}
                            onClick={() => {
                              if (!t) setTextoDesconto("");
                              mudar({ desconto_tipo: t, desconto: t ? dados.desconto : null });
                            }}>{r}</button>
                  ))}
                </div>
                {dados.desconto_tipo && (
                  <label className="flex items-center gap-1.5">
                    {dados.desconto_tipo === "VALOR" && <span className="text-suave">R$</span>}
                    <input className="campo mono w-[110px]" id="vale-desconto" inputMode="decimal" disabled={parado}
                           value={textoDesconto} placeholder={dados.desconto_tipo === "PERCENTUAL" ? "10" : "10,00"}
                           onChange={(e) => {
                             // O texto fica como a pessoa digita ("7," no meio de "7,5"); o número vai para os dados.
                             setTextoDesconto(e.target.value);
                             const n = Number(e.target.value.trim().replace(",", "."));
                             mudar({ desconto: e.target.value.trim() && !Number.isNaN(n) && n > 0 ? n : null });
                           }} />
                    {dados.desconto_tipo === "PERCENTUAL" && <span className="text-suave">%</span>}
                  </label>
                )}
              </div>
              {dados.desconto_tipo && !!dados.desconto && !!dados.valores.length && (
                <ul className="flex flex-wrap gap-2 text-[13.5px]" id="precos-com-desconto">
                  {dados.valores.map((v) => {
                    const p = vales.precoComDesconto(v, dados.desconto_tipo, dados.desconto);
                    return (
                      <li key={v} className="rounded-md bg-erva-claro px-2.5 py-1 text-erva">
                        vale {reais(v)} → paga <b>{reais(p)}</b>
                      </li>
                    );
                  })}
                </ul>
              )}
              <span className="text-[12.5px] text-suave">
                Vale para todos os valores. O cliente recebe o vale cheio e paga menos; na confirmação, o valor
                pago já vem com o desconto. Promoção com prazo: crie um modelo próprio, com a vigência dela.
              </span>
            </div>
            <Campo rotulo="Validade de cada vale (meses)" dica="Conta a partir da confirmação do pagamento. Mudar aqui não altera os vales já emitidos.">
              <input className="campo" id="vale-validade" type="number" min={1} max={60} step={1}
                     value={dados.validade_meses || ""} disabled={parado}
                     onChange={(e) => mudar({ validade_meses: Number(e.target.value) })} />
            </Campo>
            {/* 🔑 183 (03/12/2026, pedido do dono): o tamanho e a máscara do código. */}
            <Campo rotulo="Máscara do código"
                   dica="X = letra ou número, 9 = só número; traço, espaço e letras fixas saem como estão. De 6 a 20 posições. Vale para os próximos vales.">
              <input className={`campo mono uppercase ${mascaraOk ? "" : "border-alerta"}`} id="vale-mascara" maxLength={40}
                     value={dados.codigo_mascara} disabled={parado}
                     onChange={(e) => mudar({ codigo_mascara: e.target.value.toUpperCase() })} />
            </Campo>
            <p className="-mt-2 text-[13px]" id="vale-mascara-exemplo">
              {mascaraOk ? (
                <>Exemplo: <b className="mono">{vales.exemploDaMascara(dados.codigo_mascara)}</b>{" "}
                  <span className="text-suave">({vales.sorteadosDaMascara(dados.codigo_mascara)} posições sorteadas)</span></>
              ) : (
                <span className="text-alerta">
                  Use de 6 a 20 posições sorteadas (X ou 9) — agora são {vales.sorteadosDaMascara(dados.codigo_mascara)}.
                </span>
              )}
            </p>
            {/* 173: a venda pelo site. Precisa também da venda ligada e da chave Pix (Venda pelo site). */}
            <label className="flex items-start gap-2">
              <input type="checkbox" id="vale-no-site" className="mt-1" checked={dados.no_site} disabled={parado}
                     onChange={(e) => mudar({ no_site: e.target.checked })} />
              <span>
                Vender pelo site
                <span className="block text-[13px] text-suave">
                  O cliente escolhe o valor, paga por Pix e envia o comprovante. Liga-se em Vales ▸ Venda pelo site.
                </span>
              </span>
            </label>
          </section>

          <section className="cartao flex flex-col gap-4 p-5" aria-label="informações na arte">
            <h2 className="text-[17px] font-bold tracking-tight">O que aparece na arte</h2>
            <p className="text-[13.5px] text-suave">
              Os textos são exemplos. Os dados de cada vale serão preenchidos depois.
            </p>
            <div className="flex flex-col gap-2">
              {opcoes.map((o) => {
                const doCampo = dados.campos.find((c) => c.campo === o.campo);
                const marcado = !!doCampo;
                return (
                  <div key={o.campo} className="flex items-center justify-between gap-2">
                    <label className="flex items-center gap-2">
                      <input type="checkbox" data-marcar={o.campo} checked={marcado} disabled={parado}
                             onChange={(e) => marcar(o.campo, e.target.checked)} />
                      {o.rotulo}
                    </label>
                    {doCampo && (
                      <span className="flex items-center gap-3">
                        {/* 🔑 03/12/2026: a cor à vista na própria linha, sem precisar abrir o ajuste. */}
                        <input type="color" data-cor={o.campo} aria-label={`Cor de ${o.rotulo}`} title="Cor"
                               value={doCampo.cor} disabled={parado}
                               className="h-7 w-9 cursor-pointer rounded border border-linha bg-transparent p-0.5"
                               onChange={(e) => mudarCampo(o.campo, { cor: e.target.value.toUpperCase() })} />
                        <button type="button" className="link-acao" aria-pressed={escolhido === o.campo}
                                onClick={() => setEscolhido(o.campo)}>
                          {escolhido === o.campo ? "escolhido" : "ajustar"}
                        </button>
                      </span>
                    )}
                  </div>
                );
              })}
              {/* 🔑 03/12/2026 (pedido do dono): textos livres — escritos aqui, iguais em todo vale do modelo. */}
              {textosNaArte.map((t) => (
                <div key={t.campo} className="flex items-center justify-between gap-2" data-texto-livre={t.campo}>
                  <span className="min-w-0 truncate">
                    <span className="text-suave">Texto:</span> “{t.texto}”
                  </span>
                  <span className="flex shrink-0 items-center gap-3">
                    <input type="color" data-cor={t.campo} aria-label="Cor do texto livre" title="Cor"
                           value={t.cor} disabled={parado}
                           className="h-7 w-9 cursor-pointer rounded border border-linha bg-transparent p-0.5"
                           onChange={(e) => mudarCampo(t.campo, { cor: e.target.value.toUpperCase() })} />
                    <button type="button" className="link-acao" aria-pressed={escolhido === t.campo}
                            onClick={() => setEscolhido(t.campo)}>
                      {escolhido === t.campo ? "escolhido" : "ajustar"}
                    </button>
                    <button type="button" className="link-acao link-acao-erro" disabled={parado}
                            onClick={() => marcar(t.campo, false)}>tirar</button>
                  </span>
                </div>
              ))}
              {proximoTexto && (
                <button type="button" className="link-acao self-start" id="mais-texto-livre" disabled={parado}
                        onClick={() => marcar(proximoTexto, true)}>
                  + texto livre (ex.: “Usar até:”, “Emitido em:”)
                </button>
              )}
            </div>

            {campo && (
              <div className="flex flex-col gap-3 border-t border-linha pt-4" id="ajustes-do-campo">
                <h3 className="font-bold">{rotulo(campo.campo)}</h3>
                {vales.ehTextoLivre(campo.campo) && (
                  <Campo rotulo="Texto">
                    <input className="campo" id="campo-texto" maxLength={120} value={campo.texto ?? ""} disabled={parado}
                           onChange={(e) => mudarCampo(campo.campo, { texto: e.target.value })} />
                  </Campo>
                )}
                <div className="grid grid-cols-2 gap-3">
                  <Campo rotulo="Letra">
                    <select className="campo" value={campo.fonte} disabled={parado}
                            onChange={(e) => mudarCampo(campo.campo, { fonte: e.target.value as vales.CampoNaArte["fonte"] })}>
                      <option value="SERIFA">Com serifa</option>
                      <option value="SEM_SERIFA">Sem serifa</option>
                    </select>
                  </Campo>
                  <Campo rotulo="Alinhar">
                    <select className="campo" value={campo.alinhamento} disabled={parado}
                            onChange={(e) => mudarCampo(campo.campo, { alinhamento: e.target.value as vales.CampoNaArte["alinhamento"] })}>
                      <option value="ESQUERDA">À esquerda</option>
                      <option value="CENTRO">No centro</option>
                      <option value="DIREITA">À direita</option>
                    </select>
                  </Campo>
                </div>
                {/* Pedido do dono (02/12/2026): posição e tamanho também em número, além de arrastar. */}
                <div className="grid grid-cols-2 gap-3">
                  <Campo rotulo="Da esquerda (%)">
                    <input className="campo" id="campo-x" type="number" min={0} max={100} step={0.5}
                           value={Math.round(campo.x * 10) / 10} disabled={parado}
                           onChange={(e) => e.target.value !== "" && mudarCampo(campo.campo, { x: Number(e.target.value) })} />
                  </Campo>
                  <Campo rotulo="Do topo (%)">
                    <input className="campo" id="campo-y" type="number" min={0} max={100} step={0.5}
                           value={Math.round(campo.y * 10) / 10} disabled={parado}
                           onChange={(e) => e.target.value !== "" && mudarCampo(campo.campo, { y: Number(e.target.value) })} />
                  </Campo>
                </div>
                <Campo rotulo={`Tamanho da letra: ${campo.tamanho}%`}>
                  <input type="range" className="w-full" id="campo-tamanho" min={1} max={40} step={0.5}
                         value={campo.tamanho} disabled={parado}
                         onChange={(e) => mudarCampo(campo.campo, { tamanho: Number(e.target.value) })} />
                </Campo>
                <Campo rotulo={`Largura do espaço: ${campo.largura}%`} dica="Texto maior que o espaço encolhe para caber.">
                  <input type="range" className="w-full" id="campo-largura" min={5} max={100} step={1}
                         value={campo.largura} disabled={parado}
                         onChange={(e) => mudarCampo(campo.campo, { largura: Number(e.target.value) })} />
                </Campo>
                <Campo rotulo="Cor">
                  <SeletorDeCor id="campo-cor" valor={campo.cor} desligado={parado}
                                aoMudar={(cor) => mudarCampo(campo.campo, { cor })} />
                </Campo>
                <div className="flex flex-wrap items-center gap-5">
                  {dados.campos.length > 1 && (
                    <button type="button" className="link-acao" id="cor-em-todas" disabled={parado}
                            onClick={() => mudar({ campos: dados.campos.map((c) => ({ ...c, cor: campo.cor })) })}>
                      Usar esta cor em todas
                    </button>
                  )}
                  <label className="flex items-center gap-2">
                    <input type="checkbox" id="campo-negrito" checked={campo.negrito} disabled={parado}
                           onChange={(e) => mudarCampo(campo.campo, { negrito: e.target.checked })} />
                    Negrito
                  </label>
                </div>
                {editavel && (
                  <p className="text-[13px] text-suave">Na imagem, as setas do teclado movem aos poucos; com Shift, mais rápido.</p>
                )}
              </div>
            )}
          </section>

          {editavel && (
            <button type="button" className="link-acao self-start" id="excluir-vale" disabled={!!ocupado}
                    onClick={() => setExcluindo(true)}>
              Excluir este vale
            </button>
          )}
        </div>
      </div>

      {excluindo && (
        <Confirmacao titulo="Excluir este vale?" rotuloConfirmar="Excluir" perigo ocupado={ocupado === "excluir"}
                     aoCancelar={() => setExcluindo(false)}
                     aoConfirmar={() => void fazer("excluir", async () => {
                       try {
                         await vales.excluir(id);
                         router.push("/vales");
                       } finally {
                         setExcluindo(false);
                       }
                     })}>
          “{vale.nome}” e a imagem dele serão apagados. Não dá para desfazer. Para só parar de usar, desmarque
          “Ativo” e grave.
        </Confirmacao>
      )}
      {editavel && (
        <RodapeSalvar salvando={ocupado === "gravar"} rotulo="Gravar" idBotao="gravar-vale" alterado={mudou}
                      desabilitado={!mudou || !!ocupado}
                      aoSalvar={() => void fazer("gravar", async () => { await gravar(); setOk("Vale gravado."); })} />
      )}
    </div>
  );
}
