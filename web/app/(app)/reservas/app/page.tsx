"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import ExplicaTela from "@/components/explica-tela";
import { Aviso, Campo, Carregando, Cartao, SeletorDeArquivo } from "@/components/ui";
import { BASE_API } from "@/lib/api";
import {
  enviarImagemDoTopo, removerImagemDoTopo, salvarAppDeReservas, verAppDeReservas, type AppDeReservas,
} from "@/lib/reservas";
import { useSessao } from "@/lib/sessao";

import AbasDoApp from "./abas";

/**
 * Portal de Clientes ▸ App de reservas (187, 05/12/2026, pedido do dono: *"faz o app de reserva configurável pelo
 * cliente por dentro do sistema"*). Os textos das faixas do início, um aviso no topo e o que aparece — da loja escolhida
 * no seletor do topo. O que já tinha lugar continua lá (a tela aponta).
 * ⚠️ Campo em branco = o texto padrão (que o site traduz para EN/DE); o texto próprio vai como a casa escreveu.
 */
type Textos = "titulo_reserva" | "subtitulo_reserva" | "titulo_contato" | "subtitulo_contato" | "texto_avaliacao" | "aviso_inicio";
type Cores = "cor_topo" | "cor_principal" | "cor_fundo";
// As cores do próprio site (`site/index.html`, `:root`) quando nem a Aparência do Cardápio Vivo tem cor.
const COR_PRINCIPAL_SITE = "#234A36";
const COR_FUNDO_SITE = "#F5F1E8";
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
  // 190: a imagem do topo grava na hora (envio de arquivo), à parte do botão Salvar.
  const [imagem, setImagem] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [casaCores, setCasaCores] = useState({ cor_principal: COR_PRINCIPAL_SITE, cor_fundo: COR_FUNDO_SITE });

  useEffect(() => {
    verAppDeReservas()
      .then((r) => {
        const { padrao: p, imagem_topo, cores_da_casa, ...c } = r;
        setPadrao(p);
        setImagem(imagem_topo);
        setCasaCores({ cor_principal: cores_da_casa?.cor_principal || COR_PRINCIPAL_SITE,
                       cor_fundo: cores_da_casa?.cor_fundo || COR_FUNDO_SITE });
        // O campo mostra vazio quando é o padrão: o placeholder diz qual é.
        const limpo = { ...c } as AppDeReservas;
        (["titulo_reserva", "subtitulo_reserva", "titulo_contato", "subtitulo_contato", "texto_avaliacao"] as Textos[])
          .forEach((k) => { if (limpo[k] === p[k]) limpo[k] = ""; });
        setForm(limpo);
      })
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar"));
  }, []);

  async function trocarImagem(f: File | null) {
    setEnviando(true);
    try {
      const r = f ? await enviarImagemDoTopo(f) : await removerImagemDoTopo();
      setImagem(r.imagem_topo);
      aviso.sucesso(r.message);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível enviar a imagem");
    } finally {
      setEnviando(false);
    }
  }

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
  // As cores que o app vai mostrar: a escolhida aqui, ou a de antes (a da Aparência, ou a do site).
  const principal = form.cor_principal || casaCores.cor_principal;
  const fundo = form.cor_fundo || casaCores.cor_fundo;
  const topo = form.cor_topo || principal;

  /** `vale`: a cor (hex) que fica com o campo em branco; `diz`: como a dica a chama. */
  const cor = (k: Cores, rotulo: string, dica: string, vale: string, diz: string = vale) => (
    <Campo rotulo={rotulo} opcional dica={form[k] ? dica : `${dica} Em branco: ${diz}.`}>
      <span className="flex items-center gap-2">
        <input type="color" className="h-9 w-12 cursor-pointer rounded border border-linha bg-transparent"
               disabled={!podeEditar} data-app-cor={k} aria-label={rotulo}
               value={(form[k] || vale).toLowerCase()} onChange={(e) => muda(k, e.target.value.toUpperCase())} />
        <span className="mono text-[13px]">{form[k] || "padrão"}</span>
        {form[k] && podeEditar && (
          <button type="button" className="link-acao text-[13px]" data-app-cor-limpar={k} onClick={() => muda(k, "")}>
            usar a padrão
          </button>
        )}
      </span>
    </Campo>
  );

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
        <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">App</h1>
        <ExplicaTela>
          O que o cliente vê no início do app (o site da casa), na loja escolhida no topo. Campo em branco usa o texto
          padrão, que o app traduz para inglês e alemão; o texto próprio aparece como você escrever.
        </ExplicaTela>
        <AbasDoApp />
      </header>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="flex flex-col gap-6">
          {/* 🔑 190 (05/12/2026, pedido do dono): "a imagem de fundo do topo do app, que hoje está um fundo verde
              somente" e "configurar as cores do app". */}
          <Cartao titulo="Topo e cores" descricao="A imagem de fundo do topo e as cores do app. Em branco, valem as de antes.">
            <div className="flex flex-col gap-4">
              <div className="flex flex-col gap-2" id="app-imagem-topo">
                <span className="text-[13.5px] font-semibold">Imagem de fundo do topo</span>
                {imagem ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={`${BASE_API}${imagem}?w=800`} alt="imagem do topo"
                       className="h-28 w-full max-w-md rounded-md border border-linha object-cover" />
                ) : (
                  <p className="text-[13px] text-suave">Sem imagem: o topo fica na cor do topo.</p>
                )}
                {podeEditar && (
                  <span className="flex flex-wrap items-center gap-3">
                    <SeletorDeArquivo id="app-imagem-arquivo" accept="image/png,image/jpeg,image/webp" arquivo={null}
                                      disabled={enviando} rotulo={imagem ? "Trocar a imagem" : "Escolher a imagem"}
                                      onEscolher={(f) => f && void trocarImagem(f)} />
                    {imagem && (
                      <button type="button" className="link-acao text-[13px]" id="app-imagem-remover" disabled={enviando}
                              onClick={() => void trocarImagem(null)}>
                        Tirar a imagem
                      </button>
                    )}
                    <span className="text-[12.5px] text-suave">
                      {enviando ? "Enviando…" : "PNG, JPG ou WEBP. Uma foto deitada (larga); o app escurece um pouco para o texto aparecer."}
                    </span>
                  </span>
                )}
              </div>
              <div className="grid gap-4 sm:grid-cols-3">
                {cor("cor_topo", "Cor do topo", "Atrás da imagem, ou o topo inteiro sem ela.", principal, "a cor principal")}
                {cor("cor_principal", "Cor principal", "Botões, ícones e destaques.", casaCores.cor_principal)}
                {cor("cor_fundo", "Cor de fundo", "O fundo da página (no celular em modo escuro, fica o escuro).", casaCores.cor_fundo)}
              </div>
            </div>
          </Cartao>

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
              <li>Fonte, logo e as cores que valem quando as daqui ficam em branco:{" "}
                <Link href="/cardapio-vivo" className="link-acao">Cardápio Vivo ▸ Aparência</Link></li>
              <li>Link de avaliação, link do mapa (Como chegar) e Wi-Fi: no cadastro da loja,{" "}
                <Link href="/lojas" className="link-acao">Administração ▸ Lojas</Link></li>
              <li>Horários de funcionamento: <Link href="/reservas/configuracoes" className="link-acao">Reservas ▸ Configuração</Link></li>
            </ul>
          </Cartao>
        </div>

        {/* A prévia: o topo (imagem e cor) e as faixas como o cliente vê, nas cores escolhidas (190). */}
        <div className="flex flex-col gap-2 lg:sticky lg:top-4 lg:self-start" id="app-previa">
          <p className="text-[12.5px] font-semibold text-suave">Prévia do início</p>
          <div className="overflow-hidden rounded-[18px] border border-linha" style={{ background: fundo }}>
          <div id="app-previa-topo" className="relative rounded-b-[24px] px-4 pb-10 pt-3 text-white"
               style={{ background: imagem
                 ? `linear-gradient(rgba(0,0,0,.30), rgba(0,0,0,.50)), url("${BASE_API}${imagem}?w=800") center / cover no-repeat, ${topo}`
                 : topo }}>
            <div className="flex items-center justify-between text-[10.5px] font-semibold">
              <span className="rounded-full bg-white/15 px-2 py-1">● Aberto agora</span>
              <span className="rounded-full bg-white/15 px-2 py-1">PT · EN · DE</span>
            </div>
            <div className="mt-4 flex items-center gap-2">
              <span className="grid h-9 w-9 place-content-center rounded-full bg-white/20 text-[10px] font-bold">logo</span>
              <span>
                <span className="block text-[10.5px] opacity-80">Boa tarde</span>
                <b className="block text-[15px] leading-tight">Nome da casa</b>
              </span>
            </div>
          </div>
          <div className="relative -mt-6 flex flex-col gap-2 p-3">
            {form.aviso_inicio && (
              <p className="whitespace-pre-line rounded-[14px] bg-[#F4E6D6] px-3 py-2 text-[13px] font-semibold text-[#7A3F16]">
                {form.aviso_inicio}
              </p>
            )}
            {/* Como no app: cartão branco, o ícone na cor principal. */}
            <div className="flex items-center gap-2 rounded-[14px] bg-white px-2 py-2 text-[#1B2620] shadow-sm" id="app-previa-reserva">
              <span className="h-7 w-7 flex-none rounded-[9px]" style={{ background: principal }} data-previa-icone />
              <span className="flex-1 text-center">
                <b className="block text-[14px]">{txt("titulo_reserva")}</b>
                <span className="text-[12px] text-[#5F685F]">{txt("subtitulo_reserva")}</span>
              </span>
              <span className="w-7" />
            </div>
            {form.mostrar_catalogos && (
              <div className="flex items-center gap-2 rounded-[14px] bg-white px-2 py-2 text-[13px] font-semibold text-[#1B2620] shadow-sm">
                <span className="h-7 w-7 flex-none rounded-[9px]" style={{ background: principal }} />
                <span className="flex-1 text-center">Cardápio</span><span className="w-7" />
              </div>
            )}
            {form.mostrar_vales && (
              <div className="flex items-center gap-2 rounded-[14px] bg-white px-2 py-2 text-[13px] font-semibold text-[#1B2620] shadow-sm">
                <span className="h-7 w-7 flex-none rounded-[9px]" style={{ background: principal }} />
                <span className="flex-1 text-center">Vale-presente</span><span className="w-7" />
              </div>
            )}
            {form.mostrar_contato && (
              <div className="rounded-[14px] bg-white px-3 py-2 text-center text-[#1B2620]">
                <b className="block text-[13.5px]">{txt("titulo_contato")}</b>
                <span className="text-[12px] text-[#5F685F]">{txt("subtitulo_contato")}</span>
              </div>
            )}
            {/* ⚠️ Cores fixas (as do app no tema claro): a prévia não muda com o tema do sistema. */}
            {form.mostrar_avaliacao && <p className="text-center text-[12px] text-[#5F685F]">★ {txt("texto_avaliacao")}</p>}
            {form.mostrar_horarios && <p className="text-center text-[11.5px] text-[#5F685F]">Endereço · dias e horários</p>}
          </div>
          </div>
          <p className="text-[11.5px] text-suave">A imagem já vale no app; as cores e os textos, depois de salvar.</p>
        </div>
      </div>

      {podeEditar && (
        <div className="sticky bottom-3 z-10 flex justify-end">
          <button className="btn btn-primario shadow-lg" id="app-salvar" onClick={() => void salvar()}
                  aria-busy={ocupado} disabled={ocupado}>
            {ocupado ? "…" : "Salvar app"}
          </button>
        </div>
      )}
    </div>
  );
}
