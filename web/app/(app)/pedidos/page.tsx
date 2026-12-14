"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import FiltrosRecolhidos from "@/components/filtros-recolhidos";
import CabecalhoTela from "@/components/cabecalho-tela";
import EscolhaDeLojas from "@/components/escolha-de-lojas";
import FaixaDeFiltros from "@/components/faixa-de-filtros";
import BotaoExportar from "@/components/exportar";
import { Paginacao, usePaginacao } from "@/components/paginacao";
import { Aviso, Carregando, Cartao, Etiqueta, Vazio } from "@/components/ui";
import { corDaLoja } from "@/lib/escopo";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { useSessao } from "@/lib/sessao";
import { COR, FASE, ORIGEM, ROTULO, fone, listar, quando, reais, type PedidoResumo } from "@/lib/pedidos";

/**
 * Pedidos: a lista, para achar e conferir.
 *
 * 🔑 **Pedido do dono (28/09/2026):** *"teremos uma tela com pedidos"*. O dia a dia é o
 * painel; esta é a lista paginada com filtros, e o caminho para o detalhe de cada pedido.
 */
const SITUACOES = [
  { v: "abertos", r: "Em aberto" },
  { v: "novos", r: "Novos" },
  { v: "sem_pdv", r: "Falta lançar no PDV" },
  // 🔑 217: o confirmado com o sinal (ou o tudo-no-pedido) ainda em aberto, e tudo o que falta receber.
  { v: "aguardando_pagamento", r: "Aguardando pagamento" },
  // 🔑 218: com a OS — em produção (aberta) e pronta, esperando a entrega.
  { v: "em_producao", r: "Em produção" },
  { v: "aguardando_entrega", r: "Aguardando entrega" },
  { v: "saiu", r: "Saiu para entrega" },
  { v: "confirmados", r: "Confirmados" },
  { v: "a_receber", r: "A receber" },
  { v: "entregues", r: "Entregues" },
  { v: "recusados", r: "Recusados e cancelados" },
  { v: "todos", r: "Todos" },
];

export default function ListaDePedidos() {
  const [situacao, setSituacao] = useEstadoNaUrl<string>("situacao", "abertos");
  const [dia, setDia] = useEstadoNaUrl<string>("dia", "");
  const [busca, setBusca] = useEstadoNaUrl<string>("busca", "");
  // 🔑 (09/12/2026, pedido do dono) Os pedidos de outra loja ou da rede, sem trocar o seletor. Abrir e agir num
  // pedido acontece na loja DO PEDIDO (a API confere); o link leva a loja no endereço para a faixa dizer qual é.
  const [lojas, setLojas] = useEstadoNaUrl<string>("lojas", "", { atraso: 0 });
  const { eu, unidade, pode } = useSessao();
  const digita = pode("pedidos.orcamentos");
  const href = (p: PedidoResumo) => `/pedidos/${p.id}${p.id_unidade !== unidade ? `?lojas=${p.id_unidade}` : ""}`;
  const [lista, setLista] = useState<PedidoResumo[] | null>(null);
  const [erro, setErro] = useState("");
  const pag = usePaginacao("pedidos", { filtros: [situacao, dia, busca, lojas] });

  const carregar = useCallback(async () => {
    if (!pag.pronto) return;
    try {
      const r = await listar(pag.parametros, { situacao, dia, busca, lojas });
      setLista(r.itens);
      pag.setTotal(r.total);
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar os pedidos");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, situacao, dia, busca, lojas, pag.offset, pag.porPagina]);

  useEffect(() => {
    const t = setTimeout(() => void carregar(), busca ? 300 : 0);
    return () => clearTimeout(t);
  }, [carregar, busca]);

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela
        caminho="Pedidos"
        titulo="Pedidos"
        explica="Os pedidos do site, os digitados pela casa e os que vieram de orçamento. A casa confirma (podendo trocar produtos), lança no PDV — que é onde a venda acontece — e marca a entrega."
        acoes={
          <div className="flex flex-wrap gap-2">
            {/* 🔑 Os pedidos do período em PDF ou planilha (23/10/2026). O dia da tela,
                quando escolhido, vira o período da janela. */}
            <BotaoExportar relatorio="pedidos" rotulo="Relatório de pedidos"
                           iniciais={{ ...(dia ? { inicio: dia, fim: dia } : {}), lojas }} />
            {digita && <Link href="/pedidos/orcamentos" className="btn btn-secundario">Orçamentos</Link>}
            <Link href="/pedidos/painel" className="btn btn-secundario">Painel</Link>
            {/* 🔑 215 (14/12/2026, dono): "permitir digitar novos pedidos nesta tela". */}
            {digita && <Link href="/pedidos/novo" id="pedido-novo" className="btn btn-primario">+ Novo pedido</Link>}
          </div>
        }
      />
      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      <Cartao>
        <div className="mb-3"><EscolhaDeLojas valor={lojas} aoMudar={setLojas} /></div>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <label className="min-w-0 flex-1">
            <span className="rotulo-campo">Buscar</span>
            <input className="campo mt-1.5" placeholder="número, nome ou telefone" value={busca}
                   onChange={(e) => setBusca(e.target.value)} />
          </label>
          <FiltrosRecolhidos ativos={dia ? 1 : 0}>
          <label>
            <span className="rotulo-campo">Para o dia</span>
            <input className="campo mono mt-1.5" type="date" value={dia} onChange={(e) => setDia(e.target.value)} />
          </label>
          </FiltrosRecolhidos>
        </div>
        {/* 🔑 Etapa 1 do celular (14/12/2026): no celular, as cinco primeiras numa fileira que rola e as outras em
            "Mais situações" — a lista começa na primeira tela. ⚠️ A ORDEM de SITUACOES decide quais ficam à vista. */}
        <div className="mt-3">
          <FaixaDeFiltros rotulo="situação" opcoes={SITUACOES} valor={situacao} aoEscolher={setSituacao} />
        </div>
      </Cartao>

      <Cartao>
        {!lista ? <Carregando /> : !lista.length ? <Vazio>Nenhum pedido aqui.</Vazio> : (
          // 🔑 Etapa 1 do celular: no celular cada pedido vira um cartão (cliente e total no alto).
          <div className="grid-rolante grid-cartoes">
            <table className="tabela tabela-cartoes">
              <thead>
                <tr>
                  {lojas && <th>Loja</th>}
                  <th className="w-[70px]">Nº</th>
                  <th>Cliente</th>
                  <th>Para quando</th>
                  <th>Como</th>
                  <th className="text-right">Total</th>
                  <th>Situação</th>
                </tr>
              </thead>
              <tbody>
                {lista.map((p) => (
                  <tr key={p.id} data-pedido-loja={p.id_unidade}>
                    {lojas && (
                      <td className="text-[13px]" data-rotulo="Loja" data-largo>
                        <span aria-hidden style={{ color: corDaLoja(p.id_unidade, eu?.unidades ?? []).forte }}>●</span> {p.loja}
                      </td>
                    )}
                    <td className="mono" data-rotulo="Nº" data-sem-pilula><Link className="link-acao" href={href(p)}>{p.numero}</Link></td>
                    <td data-titulo>
                      <Link className="link-acao" href={href(p)}>{p.nome}</Link>
                      <span className="mono block text-[12px] text-suave">{fone(p.telefone)}</span>
                      {(p.origem === "CASA" || p.origem === "ORCAMENTO") && (
                        <span className="block text-[12px] text-suave">{ORIGEM[p.origem].replace("Pedido ", "")}</span>
                      )}
                    </td>
                    <td className="mono text-[13px]" data-rotulo="Para quando">{quando(p.para_quando)}</td>
                    <td className="text-[13px]" data-rotulo="Como">
                      {p.modo_rotulo}
                      <span className="block text-[12px] text-suave">{p.pagamento_rotulo}</span>
                    </td>
                    <td className="num" data-destaque>{reais(p.total)}
                      {(p.a_receber ?? 0) > 0 && p.situacao !== "CANCELADO" && p.situacao !== "RECUSADO" && (
                        <span className="block text-[12px] text-alerta" data-a-receber>a receber {reais(p.a_receber ?? 0)}</span>)}</td>
                    <td data-rotulo="Situação">
                      {p.fase && FASE[p.fase]
              ? <Etiqueta cor={FASE[p.fase]!.cor}>{FASE[p.fase]!.r}</Etiqueta>
              : <Etiqueta cor={COR[p.situacao]}>{ROTULO[p.situacao]}</Etiqueta>}
                      {(p.situacao === "CONFIRMADO" || p.situacao === "ENTREGUE") && (
                        <span className="block text-[12px] text-suave">
                          {p.lancado_pdv_em ? `no PDV${p.cupom_pdv ? ` · cupom ${p.cupom_pdv}` : ""}` : "falta lançar no PDV"}
                          {p.pago_em ? " · pago" : ""}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Paginacao p={pag} rotulo="pedidos" />
      </Cartao>
    </div>
  );
}
