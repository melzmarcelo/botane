"use client";

/**
 * Vales ▸ Venda pelo site (173): liga a venda e o recado ao cliente.
 *
 * 🔑 **Pedido do dono (02/12/2026):** o cliente monta o vale no site, paga por Pix na chave
 * da loja e envia o comprovante; a loja confirma na Emissão e envia o vale pelo WhatsApp.
 * 🔑 189 (05/12/2026, pedido do dono): a chave Pix mora no CADASTRO DA LOJA (vale também para os pedidos
 * pelo app). Aqui ela só é mostrada, com o caminho para trocar.
 */

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import CabecalhoTela from "@/components/cabecalho-tela";
import { Aviso, Campo, Carregando, Etiqueta } from "@/components/ui";
import * as site from "@/lib/vales-site";

const vazio: site.ConfigDoSite = { ligado: false, instrucoes: null };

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
      setDados({ ligado: c.ligado, instrucoes: c.instrucoes });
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
      setDados({ ligado: r.ligado, instrucoes: r.instrucoes });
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
          {/* 🔑 189: a chave é do cadastro da loja — aqui só se vê, e o link leva aonde se troca. */}
          <div className="rounded-md border border-linha px-3 py-2 text-[14px]" id="site-pix-da-loja">
            {extra.chave_pix ? (
              <>
                <div>
                  <span className="text-suave">Chave ({extra.tipo_chave ? extra.tipos[extra.tipo_chave] : "Pix"}):</span>{" "}
                  <span className="mono">{extra.chave_pix}</span>
                </div>
                <div className="text-suave">{extra.recebedor} · {extra.cidade}</div>
              </>
            ) : (
              <span className="text-alerta">A loja ainda não tem a chave Pix completa (chave, nome de quem recebe e cidade).</span>
            )}
            <div className="mt-1">
              <Link className="link-acao" id="site-ir-loja" href={`/lojas/${extra.id_unidade}`}>
                {extra.chave_pix ? "Trocar no cadastro da loja" : "Cadastrar no cadastro da loja"}
              </Link>
            </div>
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
