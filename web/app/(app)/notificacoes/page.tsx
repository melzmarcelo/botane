"use client";

import { useState } from "react";

import ExplicaTela from "@/components/explica-tela";
import { Aviso, Campo } from "@/components/ui";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { useSessao } from "@/lib/sessao";

import AssistenteWhatsappConfig from "./partes/assistente-whatsapp";
import EmailsDasNotificacoes from "./partes/emails";
import EnviosDoAssistente from "./partes/envios-assistente";
import HistoricoDoWhatsapp from "./partes/historico";
import WhatsappDaLojaAba from "./partes/index";
import NotificacoesDaLojaCartao from "./partes/notificacoes";
import MensagensRecebidas from "./partes/recebidas";

/**
 * Administração ▸ Notificações (ex-WhatsApp). 🔑 (09/12/2026, pedido do dono): *"mudar a tela de WhatsApp para
 * Notificações. Nas notificações da loja, adicionar a opção de enviar por e-mail também … Na aba de envios, manter os
 * envios de WhatsApp e e-mail. E criar um Recebidos, com os WhatsApp recebidos."* O endereço antigo `/whatsapp`
 * redireciona para cá.
 *
 * Antes (04/12/2026) — TUDO do WhatsApp num lugar só (04/12/2026, pedido do dono: *"unificar as telas sobre
 * WhatsApp em uma só, onde podemos selecionar a empresa, realizar as configurações de cada uma delas e verificar os
 * logs de envio"*).
 * Antes: os números e avisos numa aba do cadastro da loja, o assistente da equipe em Integrações, e o histórico no
 * fim da aba da loja. Agora:
 * - **Loja** no topo (as que a pessoa enxerga) — vale para as abas da loja;
 * - **Números e avisos** e **Notificações da loja**: da loja escolhida (`admin.unidades`);
 * - **Assistente da equipe**: o número da casa toda (`admin.integracoes`), sem loja;
 * - **Envios**: o WhatsApp e os e-mails (201) da loja escolhida e o do assistente;
 * - **Recebidos**: o que os clientes escreveram no número de avisos (200).
 */
type Aba = "numeros" | "notificacoes" | "assistente" | "envios" | "recebidos";

export default function WhatsappDaCasa() {
  const { eu, unidade, pode } = useSessao();
  const daLoja = pode("admin.unidades");
  const daCasa = pode("admin.integracoes");
  const lojas = eu?.unidades ?? [];
  const [lojaNaUrl, setLojaNaUrl] = useEstadoNaUrl<string>("loja", "", { atraso: 0 });
  const loja = Number(lojaNaUrl) || 0;
  const setLoja = (id: number) => setLojaNaUrl(String(id));
  const idLoja = lojas.some((l) => l.id === loja) ? loja : (lojas.find((l) => l.id === unidade)?.id ?? lojas[0]?.id ?? 0);
  const abas: { id: Aba; nome: string }[] = [
    ...(daLoja ? [{ id: "numeros" as Aba, nome: "Números e avisos" }, { id: "notificacoes" as Aba, nome: "Notificações da loja" }] : []),
    ...(daCasa ? [{ id: "assistente" as Aba, nome: "Assistente da equipe" }] : []),
    ...(daLoja || daCasa ? [{ id: "envios" as Aba, nome: "Envios" }] : []),
    ...(daLoja ? [{ id: "recebidos" as Aba, nome: "Recebidos" }] : []),
  ];
  const [pedida, setAba] = useEstadoNaUrl<string>("aba", "numeros", { atraso: 0 });
  const aba: Aba = (abas.find((a) => a.id === pedida)?.id ?? abas[0]?.id ?? "numeros");
  // O teste de um aviso entra na fila: quem abrir Envios depois vê a mensagem.
  const [versao, setVersao] = useState(0);
  const comLoja = aba !== "assistente";

  return (
    <div className="flex flex-col gap-6">
      <header>
        <p className="rotulo">Administração</p>
        <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">Notificações</h1>
        <ExplicaTela>
          Tudo o que o sistema avisa, num lugar: os números e avisos de WhatsApp de cada loja, as notificações para a
          equipe (por WhatsApp e por e-mail), o assistente da casa, o histórico do que foi enviado e o que os clientes
          escreveram no número de avisos.
        </ExplicaTela>
      </header>

      {!abas.length ? <Aviso tipo="erro">Seu usuário não pode configurar as notificações.</Aviso> : (
        <>
          <div className="flex flex-wrap items-end gap-4">
            {comLoja && daLoja && (
              <Campo rotulo="Loja">
                <select className="campo min-w-[260px]" id="whatsapp-loja" value={idLoja}
                        onChange={(e) => setLoja(Number(e.target.value))}>
                  {lojas.map((l) => <option key={l.id} value={l.id}>{l.apelido || l.nome}</option>)}
                </select>
              </Campo>
            )}
            {!comLoja && <p className="pb-2 text-[13.5px] text-suave">O assistente é um número só, para a casa toda.</p>}
          </div>

          <nav className="flex flex-wrap gap-1 border-b border-linha" role="tablist" aria-label="partes das notificações">
            {abas.map((a) => (
              <button key={a.id} type="button" role="tab" aria-selected={aba === a.id} data-aba-whatsapp={a.id}
                      onClick={() => setAba(a.id)}
                      className={`-mb-px border-b-2 px-3 py-2 text-[14.5px] ${aba === a.id
                        ? "border-erva font-semibold text-erva" : "border-transparent text-suave hover:text-tinta"}`}>
                {a.nome}
              </button>
            ))}
          </nav>

          {/* ⚠️ `key` pela loja: trocar a loja remonta o formulário — nada da outra loja fica na tela. */}
          {aba === "numeros" && idLoja > 0 && (
            <WhatsappDaLojaAba key={idLoja} idLoja={idLoja} podeEditar={daLoja} aoTestar={() => setVersao((v) => v + 1)} />
          )}
          {aba === "notificacoes" && idLoja > 0 && <NotificacoesDaLojaCartao key={idLoja} idLoja={idLoja} podeEditar={daLoja} />}
          {aba === "assistente" && <AssistenteWhatsappConfig />}
          {aba === "envios" && (
            <div className="flex flex-col gap-6">
              {daLoja && idLoja > 0 && <HistoricoDoWhatsapp key={idLoja} idLoja={idLoja} versao={versao} />}
              {/* 🔑 201 (09/12/2026): os e-mails das notificações da loja. */}
              {daLoja && idLoja > 0 && <EmailsDasNotificacoes key={`e${idLoja}`} idLoja={idLoja} versao={versao} />}
              {daCasa && <EnviosDoAssistente versao={versao} />}
            </div>
          )}
          {/* 🔑 (09/12/2026, pedido do dono) "criar um Recebidos, com os WhatsApp recebidos" — saiu de Envios. */}
          {aba === "recebidos" && idLoja > 0 && <MensagensRecebidas key={`r${idLoja}`} idLoja={idLoja} versao={versao} />}
        </>
      )}
    </div>
  );
}
