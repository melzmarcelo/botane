"use client";

import { Fragment, useState } from "react";

import { BarrasDeitadas, CORES_PAREADAS, GraficoBarras, type Barra } from "@/app/(app)/vendas/painel/graficos";
import { Cartao, Vazio } from "@/components/ui";
import type { MetricasDoApp, Resumo } from "@/lib/app-metricas";
import { inteiro, pct, plural, reais } from "@/lib/numeros";

/**
 * Os quadros da aba Métricas do App (192). Uma medida por gráfico, na cor da casa; o único empilhado
 * é o "por dia", que separa o QR code do resto — a pergunta central do dono.
 */

type P = { m: MetricasDoApp };

const dataCurta = (s: string) => `${s.slice(8, 10)}/${s.slice(5, 7)}`;
const tempo = (s: number) => (s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60 ? `${s % 60} s` : ""}`.trim());

/** Variação contra o período anterior de mesmo tamanho. */
function Delta({ agora, antes }: { agora: number; antes: number }) {
  if (!antes) return agora ? <span className="text-[11.5px] text-suave">novo no período</span> : null;
  const v = ((agora - antes) / antes) * 100;
  const cor = v > 0 ? "text-erva" : v < 0 ? "text-[var(--color-erro)]" : "text-suave";
  return <span className={`text-[11.5px] ${cor}`}>{v > 0 ? "▲" : v < 0 ? "▼" : "="} {pct(Math.abs(v), 0)} vs. antes</span>;
}

export function Numeros({ m }: P) {
  const r = m.resumo, a: Resumo = m.anterior;
  const itens: { id: string; n: string; r: string; d?: React.ReactNode }[] = [
    { id: "visitas", n: inteiro(r.visitas), r: "visitas ao app", d: <Delta agora={r.visitas} antes={a.visitas} /> },
    { id: "visitantes", n: inteiro(r.visitantes), r: `pessoas (aparelhos) · ${inteiro(r.novos)} novas`,
      d: <Delta agora={r.visitantes} antes={a.visitantes} /> },
    { id: "qr", n: pct(r.via_qr_pct), r: `pelo QR code (${plural(r.via_qr, "visita", "visitas")})`,
      d: <Delta agora={r.via_qr} antes={a.via_qr} /> },
    { id: "cardapio", n: pct(r.abriram_cardapio_pct), r: "abriram um cardápio" },
    { id: "reservas", n: inteiro(r.reservas), r: "reservas feitas no app", d: <Delta agora={r.reservas} antes={a.reservas} /> },
    { id: "pedidos", n: inteiro(r.pedidos), r: "pedidos enviados no app", d: <Delta agora={r.pedidos} antes={a.pedidos} /> },
    { id: "conversao", n: pct(r.conversao_pct), r: "das visitas viraram reserva, pedido ou vale" },
    { id: "tempo", n: tempo(r.tempo_mediano_s), r: `tempo típico · ${r.telas_por_visita.toLocaleString("pt-BR")} telas por visita` },
  ];
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 [&>*]:min-w-0" id="metricas-numeros">
      {itens.map((x) => (
        <div key={x.id} className="cartao px-3 py-3" data-metrica={x.id}>
          <b className="mono block text-[22px] leading-none">{x.n}</b>
          <span className="mt-1 block text-[12px] text-suave">{x.r}</span>
          {x.d && <span className="mt-1 block">{x.d}</span>}
        </div>
      ))}
    </div>
  );
}

/** 🔑 (09/12/2026) Na rede (ou com várias lojas escolhidas): cada loja lado a lado. */
export function PorLoja({ m }: P) {
  return (
    <Cartao titulo="Por loja" descricao="As mesmas contas de cima, separadas por loja. Cada visita ao app é de uma loja só.">
      <div className="grid-rolante" id="metricas-por-loja">
        <table className="tabela">
          <thead>
            <tr>
              <th>Loja</th><th className="text-right">Visitas</th><th className="text-right">% das visitas</th>
              <th className="text-right">Pessoas</th><th className="text-right">Pelo QR</th>
              <th className="text-right">Abriram cardápio</th><th className="text-right">Reservas</th>
              <th className="text-right">Pedidos</th><th className="text-right">Conversão</th>
            </tr>
          </thead>
          <tbody>
            {m.por_loja.map((l) => (
              <tr key={l.id_unidade} data-por-loja={l.id_unidade}>
                <td>{l.loja}</td>
                <td className="mono text-right">{inteiro(l.visitas)}</td>
                <td className="mono text-right">{pct(l.pct_das_visitas)}</td>
                <td className="mono text-right">{inteiro(l.visitantes)}</td>
                <td className="mono text-right">{pct(l.via_qr_pct)}</td>
                <td className="mono text-right">{pct(l.abriram_cardapio_pct)}</td>
                <td className="mono text-right">{inteiro(l.reservas)}</td>
                <td className="mono text-right">{inteiro(l.pedidos)}</td>
                <td className="mono text-right">{pct(l.conversao_pct)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Cartao>
  );
}

export function Origens({ m }: P) {
  if (!m.origens.length) return null;
  return (
    <Cartao titulo="De onde vieram"
            descricao="Cada visita conta uma vez, pela porta por onde entrou. O QR code de cada tipo é reconhecido pelo endereço — inclusive os já impressos.">
      <div className="flex flex-col gap-5" id="metricas-origens">
        <div className="flex flex-wrap gap-2" id="metricas-grupos">
          {m.por_grupo.map((g) => (
            <span key={g.grupo} className="rounded-full bg-superficie2 px-3 py-1 text-[13px]" data-grupo={g.grupo}>
              <b>{g.nome}</b> · {inteiro(g.visitas)} ({pct(g.pct)})
            </span>
          ))}
        </div>
        <div className="overflow-x-auto">
          <table className="tabela w-full text-[13.5px]">
            <thead>
              <tr><th className="text-left">Origem</th><th className="num">Visitas</th><th className="num">%</th><th className="num">Pessoas</th>
                <th className="num">Abriram cardápio</th><th className="num">Reservas</th><th className="num">Pedidos</th><th className="num">Conversão</th></tr>
            </thead>
            <tbody>
              {m.origens.map((o) => (
                <tr key={o.origem} data-origem={o.origem}>
                  <td>
                    {o.nome}
                    {o.dominios.length > 0 && (
                      <span className="block text-[12px] text-suave">{o.dominios.map((d) => `${d.dominio} (${d.visitas})`).join(", ")}</span>
                    )}
                  </td>
                  <td className="mono text-right">{inteiro(o.visitas)}</td>
                  <td className="mono text-right">{pct(o.pct)}</td>
                  <td className="mono text-right">{inteiro(o.visitantes)}</td>
                  <td className="mono text-right">{inteiro(o.abriram_cardapio)}</td>
                  <td className="mono text-right">{inteiro(o.reservas)}</td>
                  <td className="mono text-right">{inteiro(o.pedidos)}</td>
                  <td className="mono text-right">{pct(o.conversao_pct)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </Cartao>
  );
}

export function Catalogos({ m }: P) {
  const [aberto, setAberto] = useState<number | null>(null);
  return (
    <Cartao titulo="Cada cardápio"
            descricao="Quantas vezes cada catálogo foi aberto, por quantas pessoas, quanto veio do QR code e o que mais olharam lá dentro. Toque numa linha para o detalhe.">
      {!m.catalogos.length ? <Vazio>Nenhum cardápio aberto no período.</Vazio> : (
        <div className="overflow-x-auto" id="metricas-catalogos">
          <table className="tabela w-full text-[13.5px]">
            <thead>
              <tr><th className="text-left">Cardápio</th><th className="num">Aberturas</th><th className="num">Visitas</th><th className="num">Pessoas</th>
                <th className="num">% das visitas</th><th className="num">Pelo QR</th><th className="num">Leituras do QR dele</th><th className="num">Pedidos</th></tr>
            </thead>
            <tbody>
              {m.catalogos.map((c) => (
                <Fragment key={c.id_catalogo}>
                  <tr data-catalogo-medido={c.id_catalogo} className="cursor-pointer hover:bg-superficie2"
                      onClick={() => setAberto(aberto === c.id_catalogo ? null : c.id_catalogo)}>
                    <td><b>{c.nome}</b> <span className="text-[12px] text-suave">{c.tipo}</span></td>
                    <td className="mono text-right">{inteiro(c.aberturas)}</td>
                    <td className="mono text-right">{inteiro(c.visitas)}</td>
                    <td className="mono text-right">{inteiro(c.visitantes)}</td>
                    <td className="mono text-right">{pct(c.pct_das_visitas)}</td>
                    <td className="mono text-right">{inteiro(c.via_qr)} · {pct(c.via_qr_pct, 0)}</td>
                    <td className="mono text-right">{inteiro(c.leituras_do_qr)}</td>
                    <td className="mono text-right">{inteiro(c.pedidos)}</td>
                  </tr>
                  {aberto === c.id_catalogo && (
                    <tr data-catalogo-detalhe={c.id_catalogo}>
                      <td colSpan={8} className="bg-superficie2">
                        <div className="grid gap-4 py-2 sm:grid-cols-3">
                          <Lista titulo="De onde vieram" itens={c.por_origem.map((o) => [o.nome, o.visitas])} />
                          <Lista titulo="Seções mais abertas" itens={c.secoes.map((s) => [s.nome, s.vezes])} />
                          <Lista titulo="Pratos mais abertos" itens={c.pratos.map((s) => [s.nome, s.vezes])} />
                        </div>
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Cartao>
  );
}

function Lista({ titulo, itens }: { titulo: string; itens: [string, number][] }) {
  return (
    <div>
      <p className="text-[12.5px] font-semibold text-suave">{titulo}</p>
      {itens.length ? (
        <ol className="mt-1 flex flex-col gap-0.5 text-[13px]">
          {itens.map(([n, v]) => <li key={n} className="flex justify-between gap-2"><span className="truncate">{n}</span><span className="mono">{inteiro(v)}</span></li>)}
        </ol>
      ) : <p className="mt-1 text-[13px] text-suave">—</p>}
    </div>
  );
}

export function PorDia({ m }: P) {
  const barras: Barra[] = m.por_dia.map((d) => ({
    chave: d.data, rotulo: dataCurta(d.data), valor: d.visitas, titulo: dataCurta(d.data),
    dica: [{ rotulo: "Visitas", valor: inteiro(d.visitas) }, { rotulo: "Pelo QR code", valor: inteiro(d.via_qr) },
           { rotulo: "Pessoas", valor: inteiro(d.visitantes) }],
    partes: [{ chave: "qr", valor: d.via_qr, cor: CORES_PAREADAS[0] },
             { chave: "outros", valor: d.visitas - d.via_qr, cor: CORES_PAREADAS[1] }],
  }));
  return (
    <Cartao titulo="Visitas por dia">
      <div id="metricas-por-dia">
        <p className="mb-2 flex gap-4 text-[12.5px] text-suave">
          <span><i className="mr-1 inline-block h-2.5 w-2.5 rounded-sm" style={{ background: CORES_PAREADAS[0] }} />pelo QR code</span>
          <span><i className="mr-1 inline-block h-2.5 w-2.5 rounded-sm" style={{ background: CORES_PAREADAS[1] }} />outras origens</span>
        </p>
        <GraficoBarras barras={barras} altura={240} noEixo={inteiro} rotulo="Visitas ao app por dia, separando o QR code" />
      </div>
    </Cartao>
  );
}

export function PorHora({ m }: P) {
  const barras: Barra[] = m.por_hora.filter((h) => h.hora >= 6 || h.visitas).map((h) => ({
    chave: String(h.hora), rotulo: `${h.hora}h`, valor: h.visitas, titulo: `Das ${h.hora}h às ${h.hora}h59`,
    dica: [{ rotulo: "Visitas", valor: inteiro(h.visitas) }],
  }));
  return (
    <Cartao titulo="Por hora do dia">
      <GraficoBarras barras={barras} altura={220} W={540} noEixo={inteiro} rotulo="Visitas por hora" />
    </Cartao>
  );
}

export function PorDiaDaSemana({ m }: P) {
  const barras: Barra[] = m.por_dia_semana.map((d) => ({
    chave: String(d.dia), rotulo: d.nome, valor: d.visitas, titulo: d.nome, dica: [{ rotulo: "Visitas", valor: inteiro(d.visitas) }],
  }));
  return (
    <Cartao titulo="Por dia da semana">
      <GraficoBarras barras={barras} altura={220} W={540} noEixo={inteiro} rotulo="Visitas por dia da semana" />
    </Cartao>
  );
}

const linhas = (xs: { chave: string; nome: string; valor: number; detalhe: string }[]) =>
  xs.map((x) => ({ ...x, id: null }));

export function Funil({ m }: P) {
  return (
    <Cartao titulo="Do acesso à reserva e ao pedido" descricao="Quantas visitas chegaram a cada passo.">
      <div id="metricas-funil">
        <BarrasDeitadas valor={inteiro} linhas={linhas(m.funil.map((f) => ({
          chave: f.passo, nome: f.nome, valor: f.visitas, detalhe: `${pct(f.pct)} das visitas` })))} />
      </div>
    </Cartao>
  );
}

export function Telas({ m }: P) {
  return (
    <Cartao titulo="Telas mais usadas" descricao="Em quantas visitas cada tela apareceu.">
      {!m.telas.length ? <Vazio>—</Vazio> : (
        <div id="metricas-telas">
          <BarrasDeitadas valor={inteiro} linhas={linhas(m.telas.slice(0, 12).map((t) => ({
            chave: t.tela, nome: t.nome, valor: t.visitas, detalhe: `${pct(t.pct)} das visitas · ${plural(t.vezes, "vez", "vezes")}` })))} />
        </div>
      )}
    </Cartao>
  );
}

export function Cliques({ m }: P) {
  return (
    <Cartao titulo="Cliques para fora do app" descricao="WhatsApp, mapa, avaliação no Google, telefone e PDF.">
      {!m.cliques.length ? <Vazio>Nenhum clique no período.</Vazio> : (
        <div id="metricas-cliques">
          <BarrasDeitadas valor={inteiro} linhas={linhas(m.cliques.map((c) => ({
            chave: c.clique, nome: c.nome, valor: c.vezes, detalhe: `em ${plural(c.visitas, "visita", "visitas")} (${pct(c.pct)})` })))} />
        </div>
      )}
    </Cartao>
  );
}

export function Pratos({ m }: P) {
  return (
    <Cartao titulo="Pratos mais abertos" descricao="O prato que a pessoa tocou para ver a foto e o texto inteiro.">
      {!m.pratos.length ? <Vazio>Nenhum prato aberto no período.</Vazio> : (
        <div id="metricas-pratos">
          <BarrasDeitadas valor={inteiro} linhas={linhas(m.pratos.map((p, i) => ({
            chave: `${p.alvo}-${p.id_catalogo}-${i}`, nome: p.alvo, valor: p.vezes,
            detalhe: `${p.catalogo ?? "—"} · em ${plural(p.visitas, "visita", "visitas")}` })))} />
        </div>
      )}
    </Cartao>
  );
}

const NOMES: Record<string, string> = {
  CELULAR: "Celular", TABLET: "Tablet", COMPUTADOR: "Computador", OUTRO: "Outro",
  pt: "Português", en: "Inglês", de: "Alemão",
};

export function Aparelhos({ m }: P) {
  const bloco = (titulo: string, xs: { chave: string; visitas: number; pct: number }[]) => (
    <div>
      <p className="mb-1 text-[12.5px] font-semibold text-suave">{titulo}</p>
      <BarrasDeitadas valor={inteiro} linhas={linhas(xs.map((x) => ({
        chave: x.chave, nome: NOMES[x.chave] ?? x.chave, valor: x.visitas, detalhe: pct(x.pct) })))} />
    </div>
  );
  return (
    <Cartao titulo="Aparelho e idioma">
      <div className="grid gap-4 sm:grid-cols-3" id="metricas-aparelhos">
        {bloco("Aparelho", m.dispositivos)}
        {bloco("Sistema", m.sistemas)}
        {bloco("Idioma", m.idiomas)}
      </div>
      <p className="mt-3 text-[12.5px] text-suave">
        {plural(m.resumo.instalado, "visita veio", "visitas vieram")} do app instalado na tela inicial do celular.
      </p>
    </Cartao>
  );
}

export function CardapioVivo({ m }: P) {
  const cv = m.cardapio_vivo;
  if (!cv.sessoes) return null;
  return (
    <Cartao titulo="Cardápio Vivo" descricao="O feed de pratos. Na mesa, cada abertura é uma leitura do QR code da mesa; sem mesa, veio do app, da vitrine ou de um link. O detalhe prato a prato está no Cardápio Vivo ▸ Atenção.">
      <div className="grid gap-4 sm:grid-cols-3" id="metricas-cardapio-vivo">
        <div>
          <b className="mono block text-[22px]">{inteiro(cv.sessoes)}</b>
          <span className="text-[12.5px] text-suave">aberturas · {inteiro(cv.mesa)} pelo QR da mesa ({pct(cv.sessoes ? (cv.mesa * 100) / cv.sessoes : 0)})</span>
        </div>
        <Lista titulo="Por cardápio" itens={cv.catalogos.map((c) => [`${c.nome} (${c.mesa} na mesa)`, c.sessoes])} />
        <Lista titulo="QR das mesas mais lidos" itens={cv.mesas.map((x) => [x.salao ? `${x.mesa} · ${x.salao}` : x.mesa, x.sessoes])} />
      </div>
    </Cartao>
  );
}

export function Confirmado({ m }: P) {
  const c = m.confirmado;
  return (
    <p className="text-[12.5px] text-suave" id="metricas-confirmado">
      Para conferir: no período entraram pelo site {plural(c.reservas_site, "reserva", "reservas")} e{" "}
      {plural(c.pedidos_site, "pedido", "pedidos")} ({reais(c.pedidos_total)}) no sistema. A medição do app
      pode ficar um pouco abaixo: quem bloqueia rastreamento ou fecha a aba no mesmo instante não é contado.
    </p>
  );
}
