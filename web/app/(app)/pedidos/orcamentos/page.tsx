"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import CabecalhoTela from "@/components/cabecalho-tela";
import { Paginacao, usePaginacao } from "@/components/paginacao";
import { Aviso, Carregando, Cartao, Etiqueta, Vazio } from "@/components/ui";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { COR_ORC, listar, type OrcamentoResumo } from "@/lib/orcamentos";
import { fone, quando, reais } from "@/lib/pedidos";

/**
 * Portal de Clientes ▸ Pedidos ▸ Orçamentos (215).
 *
 * 🔑 Pedido do dono (14/12/2026): *"quando por WhatsApp, existe uma etapa de orçamento … pode ir sofrendo alterações
 * e ajustes até que seja aprovado e vire um pedido"*.
 */
const SITUACOES = [
  { v: "abertos", r: "Em aberto" },
  { v: "aprovados", r: "Aprovados" },
  { v: "recusados", r: "Recusados" },
  { v: "todos", r: "Todos" },
];

export default function ListaDeOrcamentos() {
  const [situacao, setSituacao] = useEstadoNaUrl<string>("situacao", "abertos");
  const [busca, setBusca] = useEstadoNaUrl<string>("busca", "");
  const [lista, setLista] = useState<OrcamentoResumo[] | null>(null);
  const [erro, setErro] = useState("");
  const pag = usePaginacao("orcamentos", { filtros: [situacao, busca] });

  const carregar = useCallback(async () => {
    if (!pag.pronto) return;
    try {
      const r = await listar(pag.parametros, { situacao, busca });
      setLista(r.itens);
      pag.setTotal(r.total);
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar os orçamentos");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, situacao, busca, pag.offset, pag.porPagina]);

  useEffect(() => {
    const t = setTimeout(() => void carregar(), busca ? 300 : 0);
    return () => clearTimeout(t);
  }, [carregar, busca]);

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela
        caminho="Portal de Clientes · Pedidos"
        titulo="Orçamentos"
        explica="Propostas montadas pela casa (WhatsApp, telefone, e-mail). Cada uma sai em PDF; o ajuste depois do envio vira versão nova; aprovado, vira pedido."
        acoes={<Link href="/pedidos/orcamentos/novo" id="orc-novo" className="btn btn-primario">+ Novo orçamento</Link>}
      />
      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      <Cartao>
        <label className="block">
          <span className="rotulo-campo">Buscar</span>
          <input className="campo mt-1.5" placeholder="número, nome, telefone ou ocasião" value={busca}
                 onChange={(e) => setBusca(e.target.value)} />
        </label>
        <div className="mt-3 flex flex-wrap gap-1" role="tablist" aria-label="situação">
          {SITUACOES.map((x) => (
            <button key={x.v} type="button" role="tab" aria-selected={situacao === x.v}
                    className={`btn px-3 py-1.5 text-[13px] ${situacao === x.v ? "btn-primario" : "btn-secundario"}`}
                    onClick={() => setSituacao(x.v)}>{x.r}</button>
          ))}
        </div>
      </Cartao>

      <Cartao>
        {!lista ? <Carregando /> : !lista.length ? <Vazio>Nenhum orçamento aqui.</Vazio> : (
          <div className="grid-rolante">
            <table className="tabela">
              <thead>
                <tr><th className="w-[70px]">Nº</th><th>Cliente</th><th>Para quando</th><th>Versão</th>
                  <th className="text-right">Total</th><th>Situação</th></tr>
              </thead>
              <tbody>
                {lista.map((o) => (
                  <tr key={o.id} data-orcamento={o.id}>
                    <td className="mono"><Link className="link-acao" href={`/pedidos/orcamentos/${o.id}`}>{o.numero}</Link></td>
                    <td>
                      <Link className="link-acao" href={`/pedidos/orcamentos/${o.id}`}>{o.nome}</Link>
                      <span className="block text-[12px] text-suave">{[o.ocasiao, o.canal_rotulo, fone(o.telefone)].filter(Boolean).join(" · ")}</span>
                    </td>
                    <td className="mono text-[13px]">{o.para_quando ? quando(o.para_quando) : "a combinar"}</td>
                    <td className="mono">v{o.versao_atual}</td>
                    <td className="num">{reais(o.total)}</td>
                    <td>
                      <Etiqueta cor={COR_ORC[o.situacao]}>{o.situacao_rotulo.toLowerCase()}</Etiqueta>
                      {o.pedido_numero && <span className="block text-[12px] text-suave">virou o pedido {o.pedido_numero}</span>}
                      {/* 🔑 Ajuda do dia a dia: enviado há 2 dias ou mais sem resposta pede um "e aí?". */}
                      {o.sem_resposta_dias !== null && o.sem_resposta_dias >= 2 && (
                        <span className="block text-[12px] font-semibold text-alerta">sem resposta há {o.sem_resposta_dias} dias</span>
                      )}
                      {o.validade && o.situacao !== "APROVADO" && (
                        <span className="block text-[12px] text-suave">válido até {o.validade.split("-").reverse().join("/")}</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Paginacao p={pag} rotulo="orçamentos" />
      </Cartao>
    </div>
  );
}
