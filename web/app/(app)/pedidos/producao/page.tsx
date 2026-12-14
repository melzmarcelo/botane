"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import AtalhosDeData from "@/components/atalhos-de-data";
import { useAviso } from "@/components/aviso-flutuante";
import CabecalhoTela from "@/components/cabecalho-tela";
import EscolhaDeLojas from "@/components/escolha-de-lojas";
import BotaoExportar from "@/components/exportar";
import { Aviso, Carregando, Cartao, Etiqueta, Vazio } from "@/components/ui";
import { dataCurta, hoje, somarDias } from "@/lib/datas";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import {
  imprimirOs, listarOs, marcarOs, porProduto, qtd, type GrupoProduto, type OrdemServico,
} from "@/lib/ordens-servico";
import { quando } from "@/lib/pedidos";
import { useSessao } from "@/lib/sessao";

/**
 * Produção dos pedidos — as ordens de serviço (218, etapa 3 do estudo de pedidos, 14/12/2026).
 *
 * 🔑 Pedido do dono: cronograma **por calendário** (cada dia, as OS a produzir) e **por produto** (duas OS com o
 * mesmo produto = produz uma vez: a linha soma as quantidades e marcar a linha marca todas as OS dela). O protótipo
 * aprovado é `.analise/prototipo-pedidos` ("Ordens de serviço").
 * ⚠️ Só checklist (decisão 5): marcar não lança produção no estoque. Sem valores (decisão 11).
 */
const DIAS = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];
const diaDaSemana = (iso: string) => DIAS[new Date(`${iso}T12:00:00`).getDay()];

export default function ProducaoDosPedidos() {
  const { pode, unidade } = useSessao();
  const aviso = useAviso();
  const podeMarcar = pode("pedidos.producao");
  const [vista, setVista] = useEstadoNaUrl<string>("vista", "calendario", { atraso: 0 });
  const [de, setDe] = useEstadoNaUrl<string>("de", "", { atraso: 0 });
  const [ate, setAte] = useEstadoNaUrl<string>("ate", "", { atraso: 0 });
  const [situacao, setSituacao] = useEstadoNaUrl<string>("situacao", "ativas", { atraso: 0 });
  const [busca, setBusca] = useEstadoNaUrl<string>("busca", "");
  const [lojas, setLojas] = useEstadoNaUrl<string>("lojas", "", { atraso: 0 });
  // Sem período escolhido: de hoje a uma semana (o que interessa à bancada).
  const deEf = de || hoje();
  const ateEf = ate || somarDias(6);
  const [os, setOs] = useState<OrdemServico[] | null>(null);
  const [grupos, setGrupos] = useState<GrupoProduto[] | null>(null);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const ultimo = useRef(0);

  const carregar = useCallback(async () => {
    const n = ++ultimo.current;
    setErro("");
    try {
      if (vista === "produto") {
        const g = await porProduto({ de: deEf, ate: ateEf, lojas });
        if (n === ultimo.current) setGrupos(g);
      } else {
        const l = await listarOs({ de: deEf, ate: ateEf, situacao, busca: busca.trim(), lojas });
        if (n === ultimo.current) setOs(l);
      }
    } catch (e) {
      if (n === ultimo.current) setErro(e instanceof Error ? e.message : "Falha ao carregar as ordens de serviço");
    }
  }, [vista, deEf, ateEf, situacao, busca, lojas, unidade]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { void carregar(); }, [carregar]);

  async function marcar(ids: number[], feito: boolean) {
    setOcupado(true);
    try {
      const r = await marcarOs(ids, feito);
      aviso.sucesso(r.message);
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível marcar");
    } finally {
      setOcupado(false);
    }
  }

  // O calendário: as OS por dia de produzir.
  const dias = new Map<string, OrdemServico[]>();
  for (const o of os ?? []) {
    if (!dias.has(o.produzir_em)) dias.set(o.produzir_em, []);
    dias.get(o.produzir_em)!.push(o);
  }

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela caminho="Pedidos" titulo="Produção"
                     explica={<>As ordens de serviço dos pedidos. A OS nasce quando o pedido não tem mais nada a pagar
                       antes (o sinal recebido, ou tudo na entrega) e é um checklist: com tudo marcado ela fica
                       pronta e o pedido passa a aguardar a entrega. Na vista <b>por produto</b>, o mesmo produto de
                       vários pedidos vira uma linha só. A OS impressa não leva valores.</>}
                     acoes={<BotaoExportar relatorio="producao-pedidos" iniciais={{ inicio: deEf, fim: ateEf, lojas }} />} />
      <EscolhaDeLojas valor={lojas} aoMudar={setLojas} />

      <Cartao>
        <div className="flex flex-wrap items-center gap-2">
          {[["calendario", "Calendário"], ["produto", "Por produto"]].map(([v, r]) => (
            <button key={v} type="button" data-vista-os={v} onClick={() => setVista(v)}
                    className={`btn ${vista === v ? "btn-primario" : "btn-secundario"}`}>{r}</button>
          ))}
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2 text-[13.5px]">
          <AtalhosDeData prefixo="os-data" de={de} ate={ate} aoMudar={(d, a) => { setDe(d); setAte(a); }} />
          <span className="text-suave">produzir de</span>
          <input type="date" className="campo py-1" style={{ width: "auto" }} aria-label="de" value={deEf}
                 onChange={(e) => setDe(e.target.value)} />
          <span className="text-suave">até</span>
          <input type="date" className="campo py-1" style={{ width: "auto" }} aria-label="até" value={ateEf}
                 onChange={(e) => setAte(e.target.value)} />
          {vista !== "produto" && (
            <>
              <select className="campo py-1.5" style={{ width: "auto" }} aria-label="situação" id="os-situacao"
                      value={situacao} onChange={(e) => setSituacao(e.target.value)}>
                <option value="ativas">em produção e prontas</option>
                <option value="abertas">só em produção</option>
                <option value="prontas">só prontas</option>
                <option value="todas">todas (com canceladas)</option>
              </select>
              <div className="w-full sm:w-56">
                <input className="campo py-1.5" id="os-busca" placeholder="cliente ou nº do pedido" aria-label="buscar"
                       value={busca} onChange={(e) => setBusca(e.target.value)} />
              </div>
            </>
          )}
        </div>
      </Cartao>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      {vista === "produto" ? (
        !grupos ? <Carregando /> : grupos.length === 0 ? <Vazio>Nenhuma OS no período.</Vazio> : (
          <Cartao titulo="Por produto"
                  descricao="Marcar o quadrado da linha marca a produção inteira (todas as OS dela). Cada OS também pode ser marcada sozinha.">
            <ul className="divide-y divide-linha" id="os-por-produto">
              {grupos.map((g) => {
                const pendentes = g.linhas.filter((l) => !l.feito).map((l) => l.id);
                const tudo = pendentes.length === 0;
                const daqui = !lojas || lojas === String(unidade);
                return (
                  <li key={g.chave} className="py-3" data-produto-os={g.nome}>
                    <div className="flex flex-wrap items-center gap-3">
                      {podeMarcar && daqui && (
                        <input type="checkbox" className="h-5 w-5" aria-label={`marcar ${g.nome} em todas as OS`}
                               checked={tudo} disabled={ocupado}
                               onChange={() => void marcar(tudo ? g.linhas.map((l) => l.id) : pendentes, !tudo)} />
                      )}
                      <span className="mono text-[20px] font-bold">{qtd(g.total)}</span>
                      <div className="min-w-[10rem] flex-1">
                        <p className={`font-semibold ${tudo ? "text-suave line-through" : ""}`}>{g.nome}</p>
                        <p className="text-[12.5px] text-suave">{g.setor} · {g.linhas.length} OS
                          {!tudo && g.pendente !== g.total ? ` · falta ${qtd(g.pendente)}` : ""}</p>
                      </div>
                    </div>
                    <ul className="mt-2 flex flex-col gap-1 pl-8 text-[13px]">
                      {g.linhas.map((l) => (
                        <li key={l.id} className="flex flex-wrap items-center gap-2" data-linha-os={l.id}>
                          {podeMarcar && daqui && (
                            <input type="checkbox" className="h-4 w-4" aria-label={`marcar OS ${l.numero}`}
                                   checked={l.feito} disabled={ocupado} onChange={() => void marcar([l.id], !l.feito)} />
                          )}
                          <Link className="link-acao" href={`/pedidos/producao/${l.id_os}`}>OS {l.numero}</Link>
                          <span>· {qtd(l.quantidade)} un · {l.cliente} · produzir {diaDaSemana(l.produzir_em)} {dataCurta(l.produzir_em)}
                            {" "}· entrega {quando(l.para_quando)}</span>
                          {l.observacao && <span className="text-suave">— {l.observacao}</span>}
                        </li>
                      ))}
                    </ul>
                  </li>
                );
              })}
            </ul>
          </Cartao>
        )
      ) : !os ? <Carregando /> : os.length === 0 ? <Vazio>Nenhuma OS no período.</Vazio> : (
        <div className="flex flex-col gap-4" id="os-calendario">
          {[...dias.entries()].map(([dia, lista]) => (
            <Cartao key={dia} titulo={`${diaDaSemana(dia)} ${dataCurta(dia)}`}
                    descricao={`${lista.length} OS · ${lista.filter((o) => o.situacao === "PRONTA").length} pronta(s)`}>
              <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3" data-dia-os={dia}>
                {lista.map((o) => (
                  <li key={o.id} className="rounded-lg border border-linha p-3" data-os={o.numero}>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <Link className="link-acao font-semibold" href={`/pedidos/producao/${o.id}`}>OS {o.numero}</Link>
                        {lojas && <span className="ml-1 text-[12px] text-suave">· {o.loja}</span>}
                        <p className="text-[12.5px] text-suave">{o.cliente} · {o.modo === "ENTREGA" ? "entrega" : "retirada"} {quando(o.para_quando)}</p>
                      </div>
                      <Etiqueta cor={o.situacao === "PRONTA" ? "erva" : o.situacao === "ABERTA" ? "alerta" : "neutro"}>
                        {o.situacao === "PRONTA" ? "pronta ✓" : o.situacao === "ABERTA" ? `${o.feitas}/${o.linhas}` : "cancelada"}
                      </Etiqueta>
                    </div>
                    <ul className="mt-2 flex flex-col gap-0.5 text-[13px]">
                      {o.itens.filter((i) => i.tipo === "ITEM").map((i) => (
                        <li key={i.id} className={i.feito_em ? "text-suave line-through" : ""}>
                          <b className="mono">{qtd(i.quantidade)}</b> {i.nome}
                        </li>
                      ))}
                    </ul>
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <Etiqueta cor={o.pagamento.receber ? "alerta" : "neutro"}>{o.pagamento.titulo.toLowerCase()}</Etiqueta>
                      <button type="button" className="btn btn-terciario btn-pequeno" data-acao="imprimir"
                              onClick={() => void imprimirOs(o.id).catch(
                                (e) => aviso.erro(e instanceof Error ? e.message : "Falha ao imprimir"))}>Imprimir</button>
                    </div>
                  </li>
                ))}
              </ul>
            </Cartao>
          ))}
        </div>
      )}
    </div>
  );
}
