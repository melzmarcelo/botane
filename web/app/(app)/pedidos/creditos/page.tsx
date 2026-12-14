"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import CabecalhoTela from "@/components/cabecalho-tela";
import EscolhaDeLojas from "@/components/escolha-de-lojas";
import BotaoExportar from "@/components/exportar";
import { Aviso, Campo, CampoMoeda, Carregando, Cartao, Etiqueta, Modal, Vazio } from "@/components/ui";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { textoParaNumero } from "@/lib/numeros";
import { creditos, devolverCredito, fone, quando, reais, type CreditoDoCliente } from "@/lib/pedidos";
import { useSessao } from "@/lib/sessao";

/**
 * Pedidos ▸ Créditos de clientes (220). 🔑 Decisão do dono (14/12/2026), sobre o sinal de um pedido cancelado
 * depois de pago: *"crédito no próximo pedido"*. O cancelamento gera o crédito; o próximo pedido do mesmo telefone
 * o abate sozinho. Aqui se vê quem tem crédito e, só o gerente, se DEVOLVE (a casa devolveu o dinheiro, ou corrige).
 */
const TIPO: Record<string, { r: string; cor: "erva" | "alerta" | "neutro" }> = {
  GERADO: { r: "gerado", cor: "erva" }, USADO: { r: "usado", cor: "neutro" }, DEVOLVIDO: { r: "devolvido", cor: "alerta" },
};

function JanelaDevolver({ c, aoFechar, aoFeito }: { c: CreditoDoCliente; aoFechar: () => void; aoFeito: () => void }) {
  const aviso = useAviso();
  const [valor, setValor] = useState(String(c.saldo).replace(".", ","));
  const [motivo, setMotivo] = useState("");
  const [ocupado, setOcupado] = useState(false);
  async function salvar() {
    const v = textoParaNumero(valor);
    if (!v || v <= 0) return aviso.erro("Informe o valor a devolver.");
    if (motivo.trim().length < 3) return aviso.erro("Diga o motivo (por exemplo: devolvido em Pix).");
    setOcupado(true);
    try {
      const r = await devolverCredito(c.telefone, v, motivo.trim());
      aviso.sucesso(r.message);
      aoFeito();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível devolver");
      setOcupado(false);
    }
  }
  return (
    <Modal titulo="Devolver crédito" largura="520px" aoFechar={aoFechar}
           descricao={<>{c.nome ?? "Cliente"} · {fone(c.telefone)} · crédito de <b>{reais(c.saldo)}</b>. Use quando a
             casa devolveu o dinheiro ao cliente, ou para corrigir um engano. O que sobrar continua como crédito.</>}
           rodape={<>
             <button className="btn btn-secundario" onClick={aoFechar}>Voltar</button>
             <button className="btn btn-primario" id="credito-devolver-salvar" disabled={ocupado} onClick={() => void salvar()}>
               {ocupado ? "Salvando…" : "Devolver"}</button>
           </>}>
      <div className="flex flex-col gap-4">
        <Campo rotulo="Valor devolvido"><CampoMoeda valor={valor} aoMudar={setValor} /></Campo>
        <Campo rotulo="Motivo">
          <input id="credito-devolver-motivo" className="campo" maxLength={300} value={motivo}
                 placeholder="Ex.: devolvido em Pix no dia 15/12" onChange={(e) => setMotivo(e.target.value)} />
        </Campo>
      </div>
    </Modal>
  );
}

export default function CreditosDeClientes() {
  const { pode, unidade } = useSessao();
  const podeDevolver = pode("pedidos.liberar");
  const [todos, setTodos] = useEstadoNaUrl<boolean>("todos", false, { atraso: 0 });
  const [busca, setBusca] = useEstadoNaUrl<string>("busca", "");
  const [lojas, setLojas] = useEstadoNaUrl<string>("lojas", "", { atraso: 0 });
  const [lista, setLista] = useState<CreditoDoCliente[] | null>(null);
  const [erro, setErro] = useState("");
  const [aberto, setAberto] = useState<string | null>(null);
  const [devolvendo, setDevolvendo] = useState<CreditoDoCliente | null>(null);
  const ultimo = useRef(0);

  const carregar = useCallback(() => {
    const n = ++ultimo.current;
    creditos(todos, busca, lojas).then((r) => { if (n === ultimo.current) { setLista(r); setErro(""); } })
      .catch((e) => { if (n === ultimo.current) { setLista(null); setErro(e instanceof Error ? e.message : "Falha ao carregar"); } });
  }, [todos, busca, lojas, unidade]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => carregar(), [carregar]);

  const total = (lista ?? []).reduce((s, c) => s + c.saldo, 0);
  const daLoja = (c: CreditoDoCliente) => !lojas || c.id_unidade === unidade;

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela caminho="Pedidos" titulo="Créditos de clientes"
                     explica={<>O que o cliente pagou num pedido que foi cancelado vira crédito, e o próximo pedido do
                       mesmo telefone o abate sozinho (primeiro do sinal, depois do restante). Aqui fica quem tem crédito,
                       e de onde ele veio.</>}
                     acoes={<BotaoExportar relatorio="creditos-clientes" iniciais={{ lojas }} />} />
      <EscolhaDeLojas valor={lojas} aoMudar={setLojas} />
      <Cartao>
        <div className="flex flex-wrap items-center gap-4 text-[13.5px]">
          <input className="campo" style={{ maxWidth: "22rem" }} id="creditos-busca" placeholder="Nome ou telefone"
                 value={busca} onChange={(e) => setBusca(e.target.value)} />
          <label className="inline-flex items-center gap-2">
            <input type="checkbox" className="h-4 w-4" id="creditos-todos" checked={todos} onChange={(e) => setTodos(e.target.checked)} />
            Mostrar também quem já usou todo o crédito
          </label>
          {lista && <span className="ml-auto">Em crédito: <b className="num" id="creditos-total">{reais(total)}</b></span>}
        </div>
      </Cartao>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!lista && !erro && <Carregando />}
      {lista && (lista.length === 0 ? <Vazio>Nenhum cliente com crédito.</Vazio> : (
        <Cartao>
          <div className="grid-rolante">
            <table className="tabela" id="creditos-lista">
              <thead><tr><th>Cliente</th>{lojas && <th>Loja</th>}<th className="text-right">Gerado</th>
                <th className="text-right">Usado</th><th className="text-right">Devolvido</th>
                <th className="text-right">Crédito</th><th /></tr></thead>
              <tbody>
                {lista.map((c) => {
                  const k = `${c.id_unidade}-${c.telefone}`;
                  return [
                    <tr key={k} data-credito={c.telefone}>
                      <td><button className="link-acao text-left" onClick={() => setAberto(aberto === k ? null : k)}>
                        {c.nome ?? "Cliente"}</button>
                        <span className="block text-[12px] text-suave mono">{fone(c.telefone)}</span></td>
                      {lojas && <td>{c.loja}</td>}
                      <td className="num">{reais(c.gerado)}</td>
                      <td className="num">{reais(c.usado)}</td>
                      <td className="num">{reais(c.devolvido)}</td>
                      <td className="num font-semibold">{reais(c.saldo)}</td>
                      <td className="text-right">
                        {podeDevolver && c.saldo > 0 && daLoja(c) && (
                          <button className="btn btn-secundario btn-pequeno" data-acao="devolver"
                                  onClick={() => setDevolvendo(c)}>Devolver</button>)}
                      </td>
                    </tr>,
                    aberto === k && (
                      <tr key={`${k}-m`}><td colSpan={lojas ? 7 : 6}>
                        <ul className="flex flex-col gap-1 text-[13px]" data-movimentos={c.telefone}>
                          {c.movimentos.map((m, i) => (
                            <li key={i}><span className="mono text-suave">{quando(m.quando)}</span>{" "}
                              <Etiqueta cor={TIPO[m.tipo].cor}>{TIPO[m.tipo].r}</Etiqueta>{" "}
                              <b className="num">{reais(m.valor)}</b>
                              {m.id_pedido && <> · <Link className="link-acao" href={`/pedidos/${m.id_pedido}`}>pedido {m.numero}</Link></>}
                              {m.motivo && <span className="text-suave"> · {m.motivo}</span>}
                              {m.por && <span className="text-suave"> · {m.por}</span>}</li>
                          ))}
                        </ul>
                      </td></tr>
                    ),
                  ];
                })}
              </tbody>
            </table>
          </div>
        </Cartao>
      ))}
      {devolvendo && <JanelaDevolver c={devolvendo} aoFechar={() => setDevolvendo(null)}
                                     aoFeito={() => { setDevolvendo(null); carregar(); }} />}
    </div>
  );
}
