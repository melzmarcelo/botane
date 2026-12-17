"use client";

import AtalhosDeData from "@/components/atalhos-de-data";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { Paginacao, usePaginacao } from "@/components/paginacao";
import { useAviso } from "@/components/aviso-flutuante";
import { useSessao } from "@/lib/sessao";
import { reais } from "@/lib/cadastros";
import { Aviso, Carregando, Cartao, Etiqueta, Modal, Vazio } from "@/components/ui";
import CabecalhoTela from "@/components/cabecalho-tela";
import BotaoExportar from "@/components/exportar";
import MenuMais from "@/components/menu-mais";
import { concorda, plural, qtd } from "@/lib/numeros";
import { CANAIS, dataBr, etiquetaDoMotivo, horaBr, MOTIVOS_VENDA, ORIGENS, Venda } from "./tipos";
import { useEstadoNaUrl } from "@/lib/estado-na-url";

/**
 * A lista das vendas — só a lista.
 *
 * Lançar e conferir saíram daqui para páginas próprias (`/vendas/lancar` e
 * `/vendas/[id]`). Os dois eram cartões abertos no meio desta tela: o
 * formulário de planilha e o de lançamento à mão ocupavam a primeira dobra
 * inteira, e as vendas — que são o assunto da página — começavam abaixo do
 * campo de colar texto. Com 1.375 vendas num mês isso é a tela errada.
 *
 * ⚠️ **A linha inteira leva ao detalhe.** Uma venda não tem nada que se
 * resolva na lista: o que alguém quer saber (quais itens, quanto custou, se
 * baixou estoque) só cabe na página dela.
 */
/** O que a prévia das vendas sem baixa devolve. */
type SemBaixa = {
  itens: {
    id_produto: number; codigo: string; produto: string; um_estoque: string | null;
    itens: number; quantidade: number; desde: string; ate: string;
    local_destino: string | null; destino_por_reserva?: boolean;
    saldo_hoje: number; saldo_depois: number;
  }[];
  produtos: number;
  unidades: number;
};

/** As colunas da lista de documentos a partir do `sm` (documento, origem, itens, valor, etiquetas). */
// 16/12/2026 (tablet): pela largura da LISTA (@container), não da janela — com o menu aberto, o documento ficava com 72px.
const COLUNAS_DOC =
  "@min-[46rem]:grid @min-[46rem]:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_56px_130px_250px] @min-[46rem]:items-center @min-[46rem]:gap-4";

export default function PaginaVendas() {
  const aviso = useAviso();
  const router = useRouter();
  const { pode } = useSessao();
  const podeLancar = pode("cmv.painel") || pode("cmv.fechamento");

  const [lista, setLista] = useState<Venda[] | null>(null);
  const [pendencias, setPendencias] = useState<number>(0);
  const [erro, setErro] = useState("");
  // 🔑 **Vendas que nunca saíram do estoque.** Item que entrou sem produto não
  // baixa — e está certo, não há de onde tirar. Mas quando alguém faz o
  // vínculo, a reconciliação reaponta o item e recalcula o custo sem lançar a
  // saída que ficou para trás. O buraco só apareceria na contagem, como
  // "ajuste de inventário", que é onde a diferença some sem nome.
  const [semBaixa, setSemBaixa] = useState<SemBaixa | null>(null);
  const [vendoSemBaixa, setVendoSemBaixa] = useState(false);
  const [busca, setBusca] = useEstadoNaUrl<string>("busca", "");
  const [origem, setOrigem] = useEstadoNaUrl<string>("origem", "");
  // 🔑 **O filtro de DIA** (pedido do dono, 03/09/2026). O servidor já aceitava
  // `inicio` e `fim` desde sempre; a tela nunca ofereceu, e conferir um dia
  // contra o PDV exigia rolar a lista até achar onde a data virava.
  // 🔑 **Virou PERÍODO** (26/10/2026, pedido do dono: filtros e comparativos por
  // motivo). Um dia só continua sendo as duas pontas iguais — preencher só o "de"
  // já recorta aquele dia, que era a pergunta de antes ("como foi o dia X").
  const [de, setDe] = useEstadoNaUrl<string>("de", "", { atraso: 0 });
  const [ate, setAte] = useEstadoNaUrl<string>("ate", "", { atraso: 0 });
  // 🔑 **O MOTIVO** (134): só as vendas de verdade, todo documento que não é venda,
  // ou um motivo. Quem decide o que cada um quer dizer é o servidor.
  const [motivo, setMotivo] = useEstadoNaUrl<string>("motivo", "", { atraso: 0 });
  const fimEfetivo = ate || de;
  const [ocupado, setOcupado] = useState(false);

  // ⚠️ `filtros:` faz a busca voltar para a primeira página. Sem isso, quem
  // está na página 7 e digita um documento cai numa tela vazia sem explicação.
  const pag = usePaginacao("vendas", { padrao: 50, filtros: [busca, origem, de, ate, motivo] });

  const carregar = useCallback(async () => {
    // ⚠️ Espera a preferencia de "por pagina" ser resolvida: buscar antes
    // dispara a busca com o tamanho errado, e a resposta atrasada dela
    // sobrescreve a certa -- era o "seletor em 100, lista com 20".
    if (!pag.pronto) return;
    try {
      const q = new URLSearchParams(pag.parametros);
      if (busca.trim()) q.set("busca", busca.trim());
      if (origem) q.set("origem", origem);
      // Só o "de": o mesmo dia nas duas pontas, que é como o servidor recorta um dia.
      if (de) q.set("inicio", de);
      if (fimEfetivo) q.set("fim", fimEfetivo);
      if (motivo) q.set("motivo", motivo);
      const [v, p] = await Promise.all([
        api.listar<Venda>(`/vendas?${q}`),
        api.get<unknown[]>("/vendas/sem-vinculo"),
      ]);
      setLista(v.itens);
      pag.setTotal(v.total);
      setPendencias(p.length);
      // A prévia é do servidor e não depende da página aberta — como a fila.
      api.get<SemBaixa>("/vendas/sem-baixa/previa").then(setSemBaixa).catch(() => {});
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, pag.offset, pag.porPagina, busca, origem, de, ate, motivo]);

  useEffect(() => {
    const t = setTimeout(() => void carregar(), busca ? 350 : 0);
    return () => clearTimeout(t);
  }, [carregar, busca]);

  /**
   * Traz os cupons do PDV — o mesmo lugar onde Compras busca no Omie.
   *
   * ⚠️ **A busca vive na tela do ASSUNTO, não só em Integrações.** Quem opera
   * abre Vendas para ver as vendas; ter de lembrar que a busca mora noutra tela
   * é o tipo de passo que ninguém dá — e venda que não é buscada é receita que
   * falta no CMV do período, sem nada denunciando.
   *
   * ⚠️ Sem período: a janela vai desde a última venda importada, com folga. A
   * resposta diz qual janela foi usada.
   */
  async function buscarNoPdv() {
    setOcupado(true);
    try {
      const r = await api.post<{
        importadas: number;
        itens_sem_vinculo: number;
        modo: string;
        message: string;
        falhas?: unknown[];
      }>("/pdv/sincronizar");
      // ⚠️ **Venda que ficou de fora não sai em verde.** Desde o savepoint por
      // venda, o lote grava o que dá e devolve o resto em `falhas`; a frase já
      // diz quais, e o aviso vermelho é o que faz alguém lê-la.
      (r.falhas?.length ? aviso.erro : aviso.sucesso)(
        r.message +
          (r.modo === "simulado" ? " (modo simulado — dados de demonstração)" : ""),
        (r.itens_sem_vinculo ?? 0) > 0
          ? { texto: "ver itens sem vínculo", ao: () => router.push("/vendas/sem-vinculo") }
          : undefined,
      );
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível buscar as vendas");
    } finally {
      setOcupado(false);
    }
  }

  /**
   * Passa o de-para de novo nos itens que ficaram sem produto.
   *
   * ⚠️ Existe pela mesma razão do botão gêmeo em Compras: a ordem real é a venda
   * chegar ANTES de o cardápio estar ligado. Sem ele, item que não achou produto
   * no dia da importação só sairia da fila na mão.
   */
  async function reconciliar() {
    setOcupado(true);
    try {
      const r = await api.post<{ message: string }>("/pdv/reconciliar");
      aviso.sucesso(r.message);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível reconciliar");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela
        caminho="Vendas"
        titulo={<>Documentos</>}
        explica={
          <>
            As vendas alimentam o CMV teórico: quantidade vendida × custo da ficha na data. O
            custo é <b>congelado</b> na importação — corrigir uma receita amanhã não reescreve o
            que já passou.
          </>
        }
        acoes={
          <div className="flex flex-wrap items-center gap-2">
                    {podeLancar && (
                      <Link href="/vendas/lancar" className="btn btn-primario">
                        Lançar
                      </Link>
                    )}
                    {/* 🔑 **O caminho para a cobrança do funcionário** (04/09/2026). O
                        relatório vive aqui pelo mesmo motivo que a busca do PDV: quem
                        quer saber o que fulano consumiu abre Vendas, não Exportar. */}
                    <Link href="/vendas/por-pessoa" className="btn btn-secundario">
                      Consumo por pessoa
                    </Link>
                    {/* ⚠️ O gêmeo do "Buscar no Omie" de Compras. A busca precisa estar na
                        tela do assunto: quem abre Vendas para ver as vendas não vai
                        lembrar que ela mora em Integrações — e venda não buscada é receita
                        faltando no CMV, sem nada denunciando. */}
                    {pode("integracao.pdv") && (
                      <button className="btn btn-secundario" onClick={buscarNoPdv} aria-busy={ocupado} disabled={ocupado}>
                        {ocupado ? "Buscando…" : "Buscar no PDV"}
                      </button>
                    )}
                    {(semBaixa?.itens.length ?? 0) > 0 && pode("estoque.saidas") && (
                      <button
                        className="btn btn-secundario"
                        onClick={() => setVendoSemBaixa(true)}
                        title="Vendas cujo produto controla estoque e que nunca saíram do razão"
                      >
                        {qtd(semBaixa!.unidades)} {concorda(semBaixa!.unidades, "unidade vendida", "unidades vendidas")} sem baixa
                      </button>
                    )}
                    {pendencias > 0 && pode("integracao.pdv") && (
                      <button
                        className="btn btn-secundario"
                        onClick={reconciliar}
                        aria-busy={ocupado} disabled={ocupado}
                        title="Procura de novo o produto dos itens pendentes"
                      >
                        Reconciliar {plural(pendencias, "pendente", "pendentes")}
                      </button>
                    )}
                    {/* O de vez em quando vai para o "Mais" (auditoria de 29/10/2026). */}
                    <MenuMais>
                      {/* 🔑 A fita do período, cupom a cupom, para conferir com o caixa
                          (23/10/2026). Leva o dia escolhido na tela. */}
                      {/* 🔑 Os documentos que não são venda, por motivo (26/10/2026): quadros,
                          comparativo e impressão. Leva o período escolhido. */}
                      <Link
                        href={`/vendas/motivos${de ? `?modo=periodo&de=${de}&ate=${fimEfetivo}` : ""}`}
                        className="btn btn-secundario" id="vendas-por-motivo"
                      >
                        Por motivo
                      </Link>
                      <BotaoExportar relatorio="vendas-documentos" rotulo="Lista de vendas"
                                     iniciais={{
                                       ...(de ? { inicio: de, fim: fimEfetivo } : {}),
                                       ...(motivo === "VENDA" ? { motivo_venda: ["VENDA"] }
                                         : motivo === "QUALQUER" ? { motivo_venda: Object.keys(MOTIVOS_VENDA) }
                                         : motivo ? { motivo_venda: [motivo] } : {}),
                                     }} />
                    </MenuMais>
                  </div>
        }
      />

      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      {/* ⚠️ A fila de de-para vira um AVISO com caminho, não uma tabela no topo.
          Ela ocupava meia tela mostrando o que já está resolvido; o que importa
          é saber que existe e conseguir chegar nela. */}
      {pendencias > 0 && (
        <Aviso tipo="info">
          {plural(pendencias, "item vendido", "itens vendidos")} {concorda(pendencias, "não achou", "não acharam")} produto no cadastro — enquanto
          estiverem assim, essa receita não entra no CMV teórico.{" "}
          <Link href="/vendas/sem-vinculo" className="underline">
            resolver
          </Link>
        </Aviso>
      )}

      <Cartao titulo={lista ? plural(pag.total ?? lista.length, "venda", "vendas") : "Vendas"}>
        <div className="mb-4 flex flex-wrap gap-3">
          <input
            className="campo max-w-[280px]"
            placeholder="documento ou cupom"
            value={busca}
            onChange={(e) => setBusca(e.target.value)}
          />
          <select
            className="campo max-w-[200px]"
            value={origem}
            onChange={(e) => setOrigem(e.target.value)}
          >
            <option value="">todas as origens</option>
            {Object.entries(ORIGENS).map(([v, r]) => (
              <option key={v} value={v}>
                {r}
              </option>
            ))}
          </select>
          <select
            className="campo max-w-[220px]"
            id="vendas-filtro-motivo"
            aria-label="Motivo"
            value={motivo}
            onChange={(e) => setMotivo(e.target.value)}
          >
            <option value="">vendas e motivos</option>
            <option value="VENDA">só vendas</option>
            <option value="QUALQUER">qualquer motivo (não é venda)</option>
            {Object.entries(MOTIVOS_VENDA).map(([v, r]) => (
              <option key={v} value={v}>
                {r}
              </option>
            ))}
          </select>
          {/* ⚠️ `flex-wrap` (auditoria de 29/10/2026): as duas datas lado a lado passavam da
              largura do celular (398 px numa tela de 390). */}
          <AtalhosDeData prefixo="vendas-data" de={de} ate={ate} aoMudar={(d, a) => { setDe(d); setAte(a); }} />
          <span className="flex flex-wrap items-center gap-2 sm:flex-nowrap">
            <input
              className="campo min-w-[150px] max-w-[170px]"
              type="date"
              aria-label="De"
              title="de (sozinho, recorta este dia)"
              value={de}
              onChange={(e) => setDe(e.target.value)}
            />
            <span className="text-suave">a</span>
            <input
              className="campo min-w-[150px] max-w-[170px]"
              type="date"
              aria-label="Até"
              value={ate}
              onChange={(e) => setAte(e.target.value)}
            />
          </span>
          {(de || ate) && (
            // ⚠️ Um `type="date"` não tem como se esvaziar sozinho em todo
            // navegador — sem esta saída, quem filtrou um dia fica preso nele.
            <button type="button" className="btn btn-secundario" onClick={() => { setDe(""); setAte(""); }}>
              Todos os dias
            </button>
          )}
        </div>

        {!lista ? (
          <Carregando />
        ) : !lista.length ? (
          <Vazio>
            {busca || origem || de || ate || motivo
              ? "Nenhuma venda com esse filtro."
              : "Nenhuma venda ainda. Lance uma, cole a planilha do PDV ou ligue a integração."}
          </Vazio>
        ) : (
          // 🔑 **No computador, colunas** (auditoria de 29/10/2026), como em Notas de entrada:
          // documento, origem, itens, valor à direita e as etiquetas na ponta.
          <div className="@container">
          <ul className="flex flex-col gap-px bg-linha">
            <li className={`${COLUNAS_DOC} rotulo hidden bg-superficie pb-2`} aria-hidden>
              <span>Documento</span>
              <span>Origem</span>
              <span className="text-right">Itens</span>
              <span className="text-right">Valor</span>
              <span></span>
            </li>
            {lista.map((v) => (
              <li
                key={v.id}
                className={`${COLUNAS_DOC} flex flex-wrap items-center justify-between gap-3 bg-superficie py-3 ${
                  v.cancelada ? "opacity-55" : ""
                }`}
              >
                <Link href={`/vendas/${v.id}`} className="min-w-0 text-left">
                  <span className="link-registro">
                    {dataBr(v.data)}
                    {horaBr(v.hora) && ` às ${horaBr(v.hora)}`} ·{" "}
                    {v.documento ?? `venda #${v.id}`}
                  </span>
                  <span className="block text-[13px] text-suave @min-[46rem]:hidden">
                    {ORIGENS[v.origem] ?? v.origem.toLowerCase()}
                    {v.canal ? ` · ${CANAIS[v.canal] ?? v.canal.toLowerCase()}` : ""} ·{" "}
                    {plural(v.itens, "item", "itens")} · {reais(Number(v.valor_total))}
                  </span>
                </Link>
                <span className="hidden min-w-0 truncate text-[13px] text-suave @min-[46rem]:block">
                  {ORIGENS[v.origem] ?? v.origem.toLowerCase()}
                  {v.canal ? ` · ${CANAIS[v.canal] ?? v.canal.toLowerCase()}` : ""}
                </span>
                <span className="hidden text-right text-[13px] tabular-nums text-suave @min-[46rem]:block">
                  {v.itens}
                </span>
                <span className="mono hidden text-right font-semibold @min-[46rem]:block">
                  {reais(Number(v.valor_total))}
                </span>
                <span className="flex items-center gap-2 @min-[46rem]:justify-end">
                  {v.sem_custo > 0 && (
                    <Etiqueta cor="alerta">{v.sem_custo} sem custo</Etiqueta>
                  )}
                  {v.cancelada && <Etiqueta cor="alerta">cancelada</Etiqueta>}
                  {etiquetaDoMotivo(v) && <Etiqueta>{etiquetaDoMotivo(v)}</Etiqueta>}
                </span>
              </li>
            ))}
          </ul>
          </div>
        )}
        <Paginacao p={pag} rotulo="vendas" />
      </Cartao>

      {/* 🔑 **A prévia inteira antes do botão.** Cada linha vira movimento no
          razão, que é append-only: o que sair daqui não se apaga, só se estorna.
          Por isso a tabela mostra o saldo de hoje E o de depois — quase toda
          baixa destas deixa o saldo negativo, e quem confirma precisa ver isso
          antes, não descobrir na contagem. */}
      {vendoSemBaixa && semBaixa && (
        <Modal
          titulo="Vendas que nunca saíram do estoque"
          descricao={`${plural(semBaixa.produtos, "produto", "produtos")}, ${qtd(semBaixa.unidades)} ${concorda(semBaixa.unidades, "unidade", "unidades")}`}
          aoFechar={() => setVendoSemBaixa(false)}
          largura="960px"
          rodape={
            <div className="flex flex-wrap items-center justify-end gap-3">
              <span className="text-[13px] text-suave">
                Cada saída leva a data da venda que a originou.
              </span>
              <button className="btn btn-secundario" onClick={() => setVendoSemBaixa(false)}>
                Fechar
              </button>
              <button
                className="btn btn-primario"
                aria-busy={ocupado} disabled={ocupado}
                onClick={async () => {
                  setOcupado(true);
                  try {
                    const r = await api.post<{ message: string; recusados: unknown[] }>(
                      "/vendas/sem-baixa/baixar", {});
                    if (r.recusados?.length) aviso.erro(r.message);
                    else aviso.sucesso(r.message);
                    setVendoSemBaixa(false);
                    await carregar();
                  } catch (e) {
                    aviso.erro(e instanceof Error ? e.message : "Não foi possível baixar");
                  } finally {
                    setOcupado(false);
                  }
                }}
              >
                {ocupado ? "Baixando…" : "Baixar todas"}
              </button>
            </div>
          }
        >
          <Aviso tipo="erro">
            Estas vendas têm produto que <b>controla estoque</b> e nunca geraram saída no
            razão — o item entrou sem produto, alguém fez o vínculo depois, e a baixa ficou
            para trás. Enquanto ficarem assim, o saldo mostra mercadoria que já foi vendida,
            e a diferença só aparece na contagem como <b>ajuste de inventário</b>.
          </Aviso>

          <div className="mt-4 grid-rolante">
            <table className="tabela">
              <thead>
                <tr>
                  <th>Produto</th>
                  <th className="num">Vendido</th>
                  <th>Período</th>
                  <th>Sai de</th>
                  <th className="num">Saldo hoje</th>
                  <th className="num">Saldo depois</th>
                </tr>
              </thead>
              <tbody>
                {semBaixa.itens.map((l) => (
                  <tr key={l.id_produto}>
                    <td className="text-[13.5px]">
                      <span className="mono hidden text-suave lg:inline">{l.codigo} </span>{l.produto}
                    </td>
                    <td className="num whitespace-nowrap">
                      {qtd(l.quantidade)} {l.um_estoque ?? ""}
                      <span className="block text-[12px] text-suave">{plural(l.itens, "item", "itens")}</span>
                    </td>
                    <td className="whitespace-nowrap text-[13px] text-suave">
                      {dataBr(l.desde)} a {dataBr(l.ate)}
                    </td>
                    <td className="text-[13px]">
                      {l.local_destino ?? "—"}
                      {l.destino_por_reserva && (
                        <span className="block text-[11.5px] text-suave">
                          o produto não tem local padrão
                        </span>
                      )}
                    </td>
                    <td className="num tabular-nums">{qtd(l.saldo_hoje)}</td>
                    <td
                      className={`num tabular-nums ${
                        l.saldo_depois < 0 ? "text-erro" : ""
                      }`}
                    >
                      {qtd(l.saldo_depois)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Modal>
      )}
    </div>
  );
}
