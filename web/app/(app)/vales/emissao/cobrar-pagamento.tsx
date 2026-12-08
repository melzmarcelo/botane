"use client";

import { useEffect, useState } from "react";

import { Aviso, Campo, Carregando, Modal } from "@/components/ui";
import * as emissao from "@/lib/vales-emissao";

/**
 * 🔑 (08/12/2026, pedido do dono) "Cobrar o pagamento" do vale que espera o Pix — NÃO automático:
 * *"temos uma emissão de vale pendente de pagamento, caso já tenha realizado, nos envie o comprovante pelo
 * número … da loja"*. Como o envio do vale, sai pelo WhatsApp do celular da loja: o servidor monta o texto
 * (com o WhatsApp da loja), a pessoa confere, abre a conversa e manda. O sistema só registra que abriu.
 * ⚠️ A conversa abre direto do toque (antes de qualquer espera): depois, o navegador a trata como popup.
 */
export default function CobrarPagamento({ vale, descricao, telefoneNaTela, aoFechar, aoAbrir }: {
  vale: emissao.Vale; descricao: string; telefoneNaTela: (t: string) => string;
  aoFechar: () => void; aoAbrir: () => void;
}) {
  const [dados, setDados] = useState<emissao.Cobranca | null>(null);
  const [telefone, setTelefone] = useState("");
  const [texto, setTexto] = useState("");
  const [erro, setErro] = useState("");

  useEffect(() => {
    emissao.cobranca(vale.id).then((c) => {
      setDados(c);
      setTelefone(c.telefone ? telefoneNaTela(c.telefone) : "");
      setTexto(c.texto);
    }).catch((e) => setErro(e instanceof Error ? e.message : "Não foi possível montar a mensagem."));
  }, [vale.id, telefoneNaTela]);

  function abrir() {
    window.open(emissao.linkDaConversa(telefone, texto), "_blank", "noopener");
    void emissao.registrarCobranca(vale.id).catch(() => {});
    aoAbrir();
  }

  return (
    <Modal titulo="Cobrar o pagamento" descricao={descricao} aoFechar={aoFechar} largura="560px">
      <div className="flex flex-col gap-4">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        {!dados && !erro && <Carregando />}
        {dados && (
          <>
            <Campo rotulo="WhatsApp do cliente" dica="Com DDD.">
              <input className="campo" id="cobrar-telefone" value={telefone} maxLength={20} inputMode="tel"
                     autoComplete="off" placeholder="(47) 99999-9999" onChange={(e) => setTelefone(e.target.value)} />
            </Campo>
            <Campo rotulo="Mensagem">
              <textarea className="campo min-h-[110px]" id="cobrar-texto" value={texto} maxLength={600}
                        onChange={(e) => setTexto(e.target.value)} />
            </Campo>
            {!dados.numero_da_loja && (
              <Aviso tipo="info">
                A loja não tem WhatsApp cadastrado (Lojas ou Empresa): a mensagem pede o comprovante &quot;por
                aqui&quot;, nesta conversa.
              </Aviso>
            )}
          </>
        )}
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className="btn btn-secundario" onClick={aoFechar}>Voltar</button>
          <button type="button" className="btn btn-primario" id="cobrar-abrir"
                  disabled={!dados || !telefone.replace(/\D/g, "") || !texto.trim()} onClick={abrir}>
            Abrir a conversa no WhatsApp
          </button>
        </div>
      </div>
    </Modal>
  );
}
