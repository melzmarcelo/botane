"use client";

/**
 * Vales ▸ Venda pelo site (173): liga a venda e define a chave Pix da loja.
 *
 * 🔑 **Pedido do dono (02/12/2026):** o cliente monta o vale no site, paga por Pix na chave
 * configurada aqui e envia o comprovante; a loja confirma na Emissão e envia o vale pelo WhatsApp.
 * ⚠️ Quem troca a chave decide para onde vai o dinheiro: permissão própria (`vales.site`) e auditoria.
 */

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import CabecalhoTela from "@/components/cabecalho-tela";
import { Aviso, Campo, Carregando, Etiqueta } from "@/components/ui";
import * as site from "@/lib/vales-site";

const vazio: site.ConfigDoSite = {
  ligado: false, tipo_chave: null, chave_pix: null, recebedor: null, cidade: null, instrucoes: null,
};

export default function VendaPeloSite() {
  const [dados, setDados] = useState<site.ConfigDoSite>(vazio);
  const [extra, setExtra] = useState<site.ConfigComModelos | null>(null);
  const [erro, setErro] = useState("");
  const [ok, setOk] = useState("");
  const [gravando, setGravando] = useState(false);

  const carregar = useCallback(async () => {
    try {
      const c = await site.obter();
      setExtra(c);
      setDados({ ligado: c.ligado, tipo_chave: c.tipo_chave, chave_pix: c.chave_pix, recebedor: c.recebedor,
                 cidade: c.cidade, instrucoes: c.instrucoes });
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, []);
  useEffect(() => { void carregar(); }, [carregar]);

  if (!extra) return erro ? <Aviso tipo="erro">{erro}</Aviso> : <Carregando />;

  const mudar = (p: Partial<site.ConfigDoSite>) => { setOk(""); setDados((d) => ({ ...d, ...p })); };
  const noSite = extra.modelos.filter((m) => m.no_site);
  const prontos = noSite.filter((m) => m.pronto);

  async function gravar() {
    setErro("");
    setOk("");
    setGravando(true);
    try {
      const r = await site.gravar(dados);
      setDados({ ligado: r.ligado, tipo_chave: r.tipo_chave, chave_pix: r.chave_pix, recebedor: r.recebedor,
                 cidade: r.cidade, instrucoes: r.instrucoes });
      setOk(r.message);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível gravar.");
    } finally {
      setGravando(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela
        caminho="Portal de Clientes · Vales"
        titulo={<>Venda pelo site</>}
        explica={<>O cliente escolhe o vale no site, paga por Pix e envia o comprovante. A loja confere, confirma
          o pagamento na Emissão e envia o vale pelo WhatsApp.</>}
        acoes={
          <button type="button" className="btn btn-primario" id="gravar-site" disabled={gravando}
                  onClick={() => void gravar()}>
            {gravando ? "Gravando…" : "Gravar"}
          </button>
        }
      />
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {ok && <Aviso tipo="ok">{ok}</Aviso>}

      <div className="grid items-start gap-6 lg:grid-cols-2">
        <section className="cartao flex flex-col gap-4 p-5" aria-label="chave pix">
          <h2 className="text-[17px] font-bold tracking-tight">Pagamento por Pix</h2>
          <label className="flex items-center gap-2">
            <input type="checkbox" id="site-ligado" checked={dados.ligado}
                   onChange={(e) => mudar({ ligado: e.target.checked })} />
            Vender vales pelo site
          </label>
          <div className="grid gap-3 sm:grid-cols-[180px_minmax(0,1fr)]">
            <Campo rotulo="Tipo da chave">
              <select className="campo" id="site-tipo" value={dados.tipo_chave ?? ""}
                      onChange={(e) => mudar({ tipo_chave: (e.target.value || null) as site.TipoDeChave | null })}>
                <option value="">escolha…</option>
                {Object.entries(extra.tipos).map(([v, r]) => <option key={v} value={v}>{r}</option>)}
              </select>
            </Campo>
            <Campo rotulo="Chave Pix">
              <input className="campo" id="site-chave" value={dados.chave_pix ?? ""} maxLength={120}
                     autoComplete="off" onChange={(e) => mudar({ chave_pix: e.target.value })} />
            </Campo>
          </div>
          <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_180px]">
            <Campo rotulo="Nome de quem recebe" dica={`Como aparece no app do banco. Até ${site.MAX_RECEBEDOR} letras.`}>
              <input className="campo" id="site-recebedor" value={dados.recebedor ?? ""} maxLength={site.MAX_RECEBEDOR}
                     onChange={(e) => mudar({ recebedor: e.target.value })} />
            </Campo>
            <Campo rotulo="Cidade" dica={`Até ${site.MAX_CIDADE} letras.`}>
              <input className="campo" id="site-cidade" value={dados.cidade ?? ""} maxLength={site.MAX_CIDADE}
                     onChange={(e) => mudar({ cidade: e.target.value })} />
            </Campo>
          </div>
          <Campo rotulo="Recado para o cliente" opcional dica="Aparece junto do Pix. Ex.: o vale chega no seu WhatsApp em até 1 dia útil.">
            <textarea className="campo" id="site-instrucoes" rows={3} maxLength={500} value={dados.instrucoes ?? ""}
                      onChange={(e) => mudar({ instrucoes: e.target.value })} />
          </Campo>
          <Aviso tipo="info">
            O código Pix já vai com o valor e com a referência do vale (VALE e o número), que aparece no extrato.
            O sistema não vê o pagamento: confira no banco antes de confirmar.
          </Aviso>
        </section>

        <section className="cartao flex flex-col gap-4 p-5" aria-label="modelos no site">
          <h2 className="text-[17px] font-bold tracking-tight">Vales à venda</h2>
          <p className="text-[13.5px] text-suave">
            Marque “Vender pelo site” no cadastro de cada vale. Só aparece o que estiver pronto para emitir
            (vigente, com valores, imagem e o Código na arte).
          </p>
          {extra.modelos.length ? (
            <ul className="flex flex-col gap-2" id="site-modelos">
              {extra.modelos.map((m) => (
                <li key={m.id} data-modelo={m.id} className="flex items-center justify-between gap-2 rounded-md border border-linha px-3 py-2">
                  <Link className="link-acao" href={`/vales/${m.id}`}>{m.nome}</Link>
                  {m.no_site
                    ? (m.pronto ? <Etiqueta cor="erva">no site</Etiqueta> : <Etiqueta cor="alerta">marcado, mas não está pronto</Etiqueta>)
                    : <Etiqueta cor="neutro">fora do site</Etiqueta>}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-suave">Nenhum vale cadastrado.</p>
          )}
          {dados.ligado && !prontos.length && (
            <Aviso tipo="info">Nenhum vale pronto está marcado para o site: o botão não vai aparecer para o cliente.</Aviso>
          )}
        </section>
      </div>
    </div>
  );
}
