"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import ExplicaTela from "@/components/explica-tela";
import { Aviso, Campo, Carregando, Cartao } from "@/components/ui";
import { salvarAppDeReservas, verAppDeReservas, type AppDeReservas } from "@/lib/reservas";
import { useSessao } from "@/lib/sessao";

/**
 * Portal de Clientes ▸ App de reservas (187, 05/12/2026, pedido do dono: *"faz o app de reserva configurável pelo
 * cliente por dentro do sistema"*). Os textos das faixas do início, um aviso no topo e o que aparece — da loja escolhida
 * no seletor do topo. O que já tinha lugar continua lá (a tela aponta).
 * ⚠️ Campo em branco = o texto padrão (que o site traduz para EN/DE); o texto próprio vai como a casa escreveu.
 */
type Textos = "titulo_reserva" | "subtitulo_reserva" | "titulo_contato" | "subtitulo_contato" | "texto_avaliacao" | "aviso_inicio";
type Chaves = "mostrar_catalogos" | "mostrar_vales" | "mostrar_contato" | "mostrar_avaliacao" | "mostrar_wifi" | "mostrar_horarios";

const CHAVES: { k: Chaves; nome: string; dica: string }[] = [
  { k: "mostrar_catalogos", nome: "Cardápios no início", dica: "As faixas dos catálogos logo abaixo da reserva." },
  { k: "mostrar_vales", nome: "Vale-presente e Meus vales", dica: "Só aparecem se a venda de vales pelo site estiver ligada." },
  { k: "mostrar_contato", nome: "Fale com a gente", dica: "WhatsApp, endereço, horários e o Como chegar." },
  { k: "mostrar_avaliacao", nome: "Avalie a gente no Google", dica: "Precisa do link de avaliação no cadastro da loja." },
  { k: "mostrar_wifi", nome: "Wi-Fi (para quem tem cadastro)", dica: "Precisa da rede e da senha no cadastro da loja." },
  { k: "mostrar_horarios", nome: "Endereço e horários no fim do início", dica: "A linha com os dias e horários de cada dia." },
];

export default function AppDeReservasPagina() {
  const aviso = useAviso();
  const { pode } = useSessao();
  const podeEditar = pode("reservas.configurar");
  const [form, setForm] = useState<AppDeReservas | null>(null);
  const [padrao, setPadrao] = useState<AppDeReservas | null>(null);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => {
    verAppDeReservas()
      .then((r) => {
        const { padrao: p, ...c } = r;
        setPadrao(p);
        // O campo mostra vazio quando é o padrão: o placeholder diz qual é.
        const limpo = { ...c } as AppDeReservas;
        (["titulo_reserva", "subtitulo_reserva", "titulo_contato", "subtitulo_contato", "texto_avaliacao"] as Textos[])
          .forEach((k) => { if (limpo[k] === p[k]) limpo[k] = ""; });
        setForm(limpo);
      })
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar"));
  }, []);

  async function salvar() {
    if (!form) return;
    setOcupado(true);
    try {
      const r = await salvarAppDeReservas(form);
      aviso.sucesso(r.message);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível gravar");
    } finally {
      setOcupado(false);
    }
  }

  if (erro) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!form || !padrao) return <Carregando />;
  const muda = <K extends keyof AppDeReservas>(k: K, v: AppDeReservas[K]) => setForm({ ...form, [k]: v });
  const txt = (k: Textos) => form[k] || padrao[k];

  const campo = (k: Textos, rotulo: string, max: number) => (
    <Campo rotulo={rotulo} opcional>
      <input className="campo" disabled={!podeEditar} maxLength={max} placeholder={padrao[k]} data-app-campo={k}
             value={form[k]} onChange={(e) => muda(k, e.target.value)} />
    </Campo>
  );

  return (
    <div className="flex flex-col gap-6">
      <header>
        <p className="rotulo">Portal de Clientes</p>
        <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">App de reservas</h1>
        <ExplicaTela>
          O que o cliente vê no início do app (o site da casa), na loja escolhida no topo. Campo em branco usa o texto
          padrão, que o app traduz para inglês e alemão; o texto próprio aparece como você escrever.
        </ExplicaTela>
      </header>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="flex flex-col gap-6">
          <Cartao titulo="Aviso no topo" descricao="Uma mensagem em destaque no início (ex.: horário de feriado). Em branco, não aparece.">
            <textarea className="campo min-h-[80px]" maxLength={280} disabled={!podeEditar} id="app-aviso"
                      placeholder="Ex.: Dia 25/12 estaremos fechados. Boas festas!"
                      value={form.aviso_inicio} onChange={(e) => muda("aviso_inicio", e.target.value)} />
          </Cartao>

          <Cartao titulo="Textos das faixas">
            <div className="grid gap-4 sm:grid-cols-2">
              {campo("titulo_reserva", "Reserva: título", 40)}
              {campo("subtitulo_reserva", "Reserva: descrição", 80)}
              {campo("titulo_contato", "Contato: título", 40)}
              {campo("subtitulo_contato", "Contato: descrição", 80)}
              {campo("texto_avaliacao", "Texto do botão de avaliação", 60)}
            </div>
          </Cartao>

          <Cartao titulo="O que aparece no início">
            <div className="flex flex-col gap-2">
              {CHAVES.map((c) => (
                <label key={c.k} className="flex items-start gap-2 text-[14px]">
                  <input type="checkbox" className="mt-1" disabled={!podeEditar} data-app-chave={c.k}
                         checked={form[c.k]} onChange={(e) => muda(c.k, e.target.checked)} />
                  <span>{c.nome}<span className="block text-[12.5px] text-suave">{c.dica}</span></span>
                </label>
              ))}
            </div>
          </Cartao>

          <Cartao titulo="Em outras telas">
            <ul className="flex list-disc flex-col gap-1 pl-5 text-[13.5px]">
              <li>Mostrar ou esconder <b>Reservas</b> e <b>Fidelidade</b>, e os textos do WhatsApp:{" "}
                <Link href="/reservas/configuracoes" className="link-acao">Reservas ▸ Configuração</Link></li>
              <li>Cores, fonte e logo: <Link href="/cardapio-vivo" className="link-acao">Cardápio Vivo ▸ Aparência</Link></li>
              <li>Link de avaliação, link do mapa (Como chegar) e Wi-Fi: no cadastro da loja,{" "}
                <Link href="/lojas" className="link-acao">Administração ▸ Lojas</Link></li>
              <li>Horários de funcionamento: <Link href="/reservas/configuracoes" className="link-acao">Reservas ▸ Configuração</Link></li>
            </ul>
          </Cartao>
        </div>

        {/* A prévia: as faixas como o cliente vê (sem as cores da casa). */}
        <div className="flex flex-col gap-2 lg:sticky lg:top-4 lg:self-start" id="app-previa">
          <p className="text-[12.5px] font-semibold text-suave">Prévia do início</p>
          <div className="flex flex-col gap-2 rounded-[18px] bg-[var(--color-superficie2)] p-3">
            {form.aviso_inicio && (
              <p className="whitespace-pre-line rounded-[14px] bg-[var(--color-ocre-claro,#f3e6cf)] px-3 py-2 text-[13px] font-semibold">
                {form.aviso_inicio}
              </p>
            )}
            <div className="rounded-[14px] bg-[var(--color-superficie)] px-3 py-2 text-center shadow-sm">
              <b className="block text-[14px]">{txt("titulo_reserva")}</b>
              <span className="text-[12px] text-suave">{txt("subtitulo_reserva")}</span>
            </div>
            {form.mostrar_catalogos && (
              <div className="rounded-[14px] bg-[var(--color-superficie)] px-3 py-2 text-center text-[13px] font-semibold shadow-sm">Cardápio</div>
            )}
            {form.mostrar_vales && (
              <div className="rounded-[14px] bg-[var(--color-superficie)] px-3 py-2 text-center text-[13px] font-semibold shadow-sm">Vale-presente</div>
            )}
            {form.mostrar_contato && (
              <div className="rounded-[14px] bg-[var(--color-superficie)] px-3 py-2 text-center">
                <b className="block text-[13.5px]">{txt("titulo_contato")}</b>
                <span className="text-[12px] text-suave">{txt("subtitulo_contato")}</span>
              </div>
            )}
            {form.mostrar_avaliacao && <p className="text-center text-[12px] text-suave">★ {txt("texto_avaliacao")}</p>}
            {form.mostrar_horarios && <p className="text-center text-[11.5px] text-suave">Endereço · dias e horários</p>}
          </div>
        </div>
      </div>

      {podeEditar && (
        <div className="sticky bottom-3 z-10 flex justify-end">
          <button className="btn btn-primario shadow-lg" id="app-salvar" onClick={() => void salvar()}
                  aria-busy={ocupado} disabled={ocupado}>
            {ocupado ? "…" : "Salvar app de reservas"}
          </button>
        </div>
      )}
    </div>
  );
}
