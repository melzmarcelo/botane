"use client";

import AtalhosDeData from "@/components/atalhos-de-data";
import { useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import EscolhaDeLojas from "@/components/escolha-de-lojas";
import ExplicaTela from "@/components/explica-tela";
import BotaoExportar from "@/components/exportar";
import { Aviso, Cartao, Carregando, Vazio } from "@/components/ui";
import { verMetricasDoApp, type MetricasDoApp } from "@/lib/app-metricas";
import { useEstadoNaUrl } from "@/lib/estado-na-url";

import AbasDoApp from "../abas";
import {
  Aparelhos, CardapioVivo, Catalogos, Cliques, Confirmado, Funil, Numeros, Origens, PorDia, PorDiaDaSemana,
  PorHora, PorLoja, Pratos, Telas,
} from "./quadros";

/**
 * Portal de Clientes ▸ App ▸ Métricas (192, 06/12/2026, pedido do dono: *"quantas vezes cada catálogo/cardápio foi
 * acessado, dentre outras, se foi pelo QR code ou vindo de outro lugar. Informações bem detalhadas para analisar a
 * eficácia do app"*). Da loja escolhida no topo; período na URL. As contas: `api/services/app_metricas.py`.
 * 🔑 (09/12/2026, pedido do dono) "Ver": a loja do seletor, outra loja ou a rede inteira, sem trocar o seletor
 * (`?lojas=` na URL e na API). Na rede, o quadro "Por loja" compara as lojas; o relatório leva a mesma escolha.
 */

const iso = (d: Date) => d.toLocaleDateString("sv-SE");
const diasAtras = (n: number) => { const d = new Date(); d.setDate(d.getDate() - n); return iso(d); };
const ATALHOS = [
  { r: "7 dias", de: () => diasAtras(6), ate: () => iso(new Date()) },
  { r: "30 dias", de: () => diasAtras(29), ate: () => iso(new Date()) },
  { r: "90 dias", de: () => diasAtras(89), ate: () => iso(new Date()) },
  { r: "Este mês", de: () => iso(new Date()).slice(0, 8) + "01", ate: () => iso(new Date()) },
  { r: "Mês passado", de: () => { const d = new Date(); d.setDate(0); return iso(d).slice(0, 8) + "01"; },
    ate: () => { const d = new Date(); d.setDate(0); return iso(d); } },
];
const dataBr = (s: string) => s.split("-").reverse().join("/");

export default function MetricasDoAppPagina() {
  const aviso = useAviso();
  const [de, setDe] = useEstadoNaUrl<string>("de", diasAtras(29), { atraso: 0 });
  const [ate, setAte] = useEstadoNaUrl<string>("ate", iso(new Date()), { atraso: 0 });
  const [lojas, setLojas] = useEstadoNaUrl<string>("lojas", "", { atraso: 0 });
  const [m, setM] = useState<MetricasDoApp | null>(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    let vivo = true;
    setM(null);
    verMetricasDoApp(de, ate, lojas)
      .then((r) => { if (vivo) { setM(r); setErro(""); } })
      .catch((e) => vivo && setErro(e instanceof Error ? e.message : "Falha ao carregar as métricas"));
    return () => { vivo = false; };
  }, [de, ate, lojas]);

  async function copiar(link: string) {
    try {
      await navigator.clipboard.writeText(link);
      aviso.sucesso("Link copiado.");
    } catch {
      aviso.erro("Não foi possível copiar — selecione o link e copie à mão.");
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <header>
        <p className="rotulo">Portal de Clientes</p>
        <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">App</h1>
        <ExplicaTela>
          Como o app (o site da casa) está sendo usado — nesta loja, noutra ou na rede inteira: quantas visitas, de onde vieram (QR code de cada
          tipo, Instagram, Google, WhatsApp, digitado…), quais cardápios abriram e o que olharam, e quantas visitas
          viraram reserva ou pedido. Anônimo: conta aparelhos, sem nome nem telefone.
        </ExplicaTela>
        <AbasDoApp />
      </header>

      <div className="flex flex-wrap items-end gap-3" id="metricas-filtros">
        <EscolhaDeLojas valor={lojas} aoMudar={setLojas} />
        {/* ⚠️ Sem "Todos": as métricas comparam com o mesmo número de dias logo antes. */}
        <AtalhosDeData prefixo="metricas-data" idDe="metricas-de" semTodos className="w-full" de={de} ate={ate}
                       aoMudar={(d, a) => { setDe(d); setAte(a); }} />
        <label className="block">
          <span className="rotulo-campo">De</span>
          <input type="date" className="campo mt-1.5" id="metricas-de" value={de} max={ate}
                 onChange={(e) => e.target.value && setDe(e.target.value)} />
        </label>
        <label className="block">
          <span className="rotulo-campo">Até</span>
          <input type="date" className="campo mt-1.5" id="metricas-ate" value={ate} min={de}
                 onChange={(e) => e.target.value && setAte(e.target.value)} />
        </label>
        <div className="flex flex-wrap gap-1">
          {ATALHOS.map((a) => {
            const ativo = a.de() === de && a.ate() === ate;
            return (
              <button key={a.r} type="button" data-metricas-atalho={a.r}
                      className={`btn px-3 py-1.5 text-[13px] ${ativo ? "btn-primario" : "btn-secundario"}`}
                      onClick={() => { setDe(a.de()); setAte(a.ate()); }}>
                {a.r}
              </button>
            );
          })}
        </div>
        <span className="ml-auto"><BotaoExportar relatorio="app-metricas" iniciais={{ inicio: de, fim: ate, lojas }} /></span>
      </div>

      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!m ? (!erro && <Carregando />) : (
        <>
          {!m.desde ? (
            <Aviso tipo="info">
              Ainda não há acessos medidos {m.lojas.length > 1 ? "nestas lojas" : "nesta loja"}. A contagem começa a partir desta versão: os QR codes já
              impressos continuam valendo e passam a ser reconhecidos sozinhos.
            </Aviso>
          ) : m.desde > m.inicio ? (
            <Aviso tipo="info">A medição começou em {dataBr(m.desde)}: antes disso o período fica vazio.</Aviso>
          ) : null}

          <Numeros m={m} />
          {m.por_loja.length > 1 && <PorLoja m={m} />}
          {!m.resumo.visitas ? <Vazio>Nenhuma visita ao app no período.</Vazio> : (
            <>
              <Origens m={m} />
              <Catalogos m={m} />
              <PorDia m={m} />
              <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-2 [&>*]:min-w-0">
                <Funil m={m} />
                <Telas m={m} />
                <PorHora m={m} />
                <PorDiaDaSemana m={m} />
                <Pratos m={m} />
                <Cliques m={m} />
              </div>
              <Aparelhos m={m} />
            </>
          )}
          <CardapioVivo m={m} />
          {m.resumo.visitas > 0 && <Confirmado m={m} />}

          <Cartao titulo={m.lojas.length > 1 ? "Links para divulgar (da loja do seletor)" : "Links para divulgar"}
                  descricao="Use estes links fora da casa (bio do Instagram, status do WhatsApp, Google…): a visita aparece com o nome certo em “De onde vieram”. Os QR codes impressos já são reconhecidos sozinhos.">
            <ul className="flex flex-col gap-2" id="metricas-links">
              {m.links.map((l) => (
                <li key={l.origem} className="flex flex-wrap items-center gap-2 text-[13.5px]" data-link-origem={l.origem}>
                  <b className="w-40 shrink-0">{l.nome}</b>
                  <code className="mono min-w-0 flex-1 truncate rounded bg-superficie2 px-2 py-1 text-[12.5px]">{l.link}</code>
                  <button type="button" className="btn btn-secundario px-3 py-1 text-[13px]" onClick={() => void copiar(l.link)}>
                    Copiar
                  </button>
                  <span className="w-full text-[12px] text-suave sm:w-auto">{l.onde}</span>
                </li>
              ))}
            </ul>
          </Cartao>
        </>
      )}
    </div>
  );
}
