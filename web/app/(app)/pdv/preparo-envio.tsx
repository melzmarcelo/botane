"use client";

import { useCallback, useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import Link from "next/link";

import { Aviso, Carregando, Cartao, Confirmacao, Etiqueta, Vazio } from "@/components/ui";
import {
  completarFiscal, definirImpressoraDoSetor, gravarPadroesPdv, padroesPdv, quandoPdv, setoresImpressoras,
  type CompletarFiscal, type ImpressoraPdv, type PadroesPdv, type SetorImpressora, type ValoresCaixa,
} from "@/lib/pdv-espelho";

/**
 * Preparo do envio (migração 227, 15/12/2026). 🔑 Pedido do dono: deixar o envio pronto para CRIAR produto no PDV
 * sem ajuste lá. Aqui: a impressora de cada setor e os padrões da casa dos campos do caixa. Nada é gravado no PDV.
 */
export default function PreparoEnvio({ podeGravar }: { podeGravar: boolean }) {
  return (
    <div className="flex flex-col gap-4">
      <Cartao titulo="Setores e impressoras">
        <SetoresImpressoras podeGravar={podeGravar} />
      </Cartao>
      <Cartao titulo="Padrões do caixa">
        <Padroes podeGravar={podeGravar} />
      </Cartao>
      <Cartao titulo="NCM e CEST pelo PDV">
        <NcmCestPeloPdv podeGravar={podeGravar} />
      </Cartao>
    </div>
  );
}

function SetoresImpressoras({ podeGravar }: { podeGravar: boolean }) {
  const aviso = useAviso();
  const [dados, setDados] = useState<{ impressoras: ImpressoraPdv[]; setores: SetorImpressora[] } | null>(null);
  const [erro, setErro] = useState("");

  const carregar = useCallback(async () => {
    try { setDados(await setoresImpressoras()); setErro(""); }
    catch (e) { setErro(e instanceof Error ? e.message : "Falha ao carregar"); }
  }, []);
  useEffect(() => { void carregar(); }, [carregar]);

  async function definir(s: SetorImpressora, codigo: string | null) {
    try {
      const r = await definirImpressoraDoSetor(s.id, codigo);
      aviso.sucesso(r.message);
      await carregar();
    } catch (e) { aviso.erro(e instanceof Error ? e.message : "Não foi possível gravar"); }
  }

  if (erro) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!dados) return <Carregando />;
  const semImpressora = dados.setores.filter((s) => s.ativo && !s.codigo_pdv && s.no_pdv > 0).length;
  return (
    <div className="flex flex-col gap-3" id="pdv-setores-impressoras">
      <p className="max-w-2xl text-[14px] text-suave">
        É pelo setor que o produto sai na impressora certa (cozinha, bar…). Setor sem impressora manda o item ao PDV
        sem impressão de preparo. A sugestão vem dos produtos daquele setor que já estão no PDV.
        {semImpressora > 0 && <> <strong className="text-alerta">{semImpressora} setor(es) com produtos no PDV estão
          sem impressora.</strong></>}
      </p>
      {!dados.impressoras.length && (
        <Aviso tipo="info">Puxe as Impressoras (aba Cadastros do produto) para poder escolher.</Aviso>
      )}
      {!dados.setores.length ? <Vazio>Nenhum setor cadastrado.</Vazio> : (
        <div className="overflow-x-auto">
          <table className="tabela">
            <thead>
              <tr><th>Setor</th><th className="num">Produtos (no PDV)</th><th>Impressora</th><th>Sugestão</th></tr>
            </thead>
            <tbody>
              {dados.setores.map((s) => (
                <tr key={s.id} data-setor={s.id}>
                  <td>{s.nome} {!s.ativo && <Etiqueta>Inativo</Etiqueta>}</td>
                  <td className="num">{s.produtos} <span className="text-suave">({s.no_pdv})</span></td>
                  <td>
                    {podeGravar ? (
                      <select className="campo" value={s.codigo_pdv ?? ""} aria-label={`Impressora de ${s.nome}`}
                              onChange={(e) => void definir(s, e.target.value || null)}>
                        <option value="">— sem impressora —</option>
                        {s.codigo_pdv && !dados.impressoras.some((i) => i.codigo === String(s.codigo_pdv)) && (
                          <option value={s.codigo_pdv}>{s.codigo_pdv} (não está no espelho)</option>
                        )}
                        {dados.impressoras.map((i) => (
                          <option key={i.codigo} value={i.codigo}>{i.nome}{i.kds ? " (KDS)" : ""}</option>
                        ))}
                      </select>
                    ) : (s.impressora ?? s.codigo_pdv ?? "—")}
                  </td>
                  <td className="text-[13px]">
                    {s.sugestao ? (
                      <span className="flex items-center gap-2">
                        {s.sugestao.nome} <span className="text-suave">({s.sugestao.de} de {s.sugestao.total})</span>
                        {podeGravar && String(s.codigo_pdv ?? "") !== s.sugestao.codigo && (
                          <button type="button" className="btn btn-terciario btn-pequeno"
                                  onClick={() => void definir(s, s.sugestao!.codigo)}>Usar</button>
                        )}
                      </span>
                    ) : <span className="text-suave">—</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function Padroes({ podeGravar }: { podeGravar: boolean }) {
  const aviso = useAviso();
  const [dados, setDados] = useState<PadroesPdv | null>(null);
  const [valores, setValores] = useState<ValoresCaixa>({});
  const [erro, setErro] = useState("");
  const [gravando, setGravando] = useState(false);

  const carregar = useCallback(async () => {
    try {
      const r = await padroesPdv();
      setDados(r);
      setValores(r.valores);
      setErro("");
    } catch (e) { setErro(e instanceof Error ? e.message : "Falha ao carregar"); }
  }, []);
  useEffect(() => { void carregar(); }, [carregar]);

  function usarSugestao() {
    if (!dados) return;
    setValores(Object.fromEntries(Object.entries(dados.sugestao).map(([k, s]) => [k, s.valor])));
  }

  async function gravar() {
    setGravando(true);
    try {
      const r = await gravarPadroesPdv(valores);
      aviso.sucesso(r.message);
      await carregar();
    } catch (e) { aviso.erro(e instanceof Error ? e.message : "Não foi possível gravar"); }
    finally { setGravando(false); }
  }

  if (erro) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!dados) return <Carregando />;
  const vazio = !Object.keys(dados.valores).length;
  return (
    <div className="flex flex-col gap-3" id="pdv-padroes">
      <p className="max-w-2xl text-[14px] text-suave">
        Como um produto NOVO se comporta no caixa do PDV. Vale só para o que o Botane criar lá — o que já existe não é
        mexido. O produto pode fazer diferente no cadastro dele (Pronto para o PDV?).
        {dados.atualizado_em && !vazio && <> Gravado em {quandoPdv(dados.atualizado_em)}.</>}
      </p>
      {vazio && <Aviso tipo="info">Ainda sem padrões. Use a sugestão (o que a maioria dos produtos usa hoje no PDV) e
        grave.</Aviso>}
      <div className="overflow-x-auto">
        <table className="tabela">
          <thead><tr><th>Campo</th><th>Padrão da casa</th><th>Hoje no PDV</th></tr></thead>
          <tbody>
            {dados.campos.map((c) => {
              const s = dados.sugestao[c.chave];
              const v = valores[c.chave];
              return (
                <tr key={c.chave} data-campo={c.chave}>
                  <td>
                    <span className="font-semibold">{c.rotulo}</span>
                    <span className="block text-[12.5px] text-suave">{c.explica}</span>
                  </td>
                  <td>
                    {c.tipo === "bool" ? (
                      <select className="campo" disabled={!podeGravar} aria-label={c.rotulo}
                              value={v === true ? "sim" : v === false ? "nao" : ""}
                              onChange={(e) => setValores({ ...valores,
                                [c.chave]: e.target.value === "" ? null : e.target.value === "sim" })}>
                        <option value="">— padrão do PDV —</option>
                        <option value="sim">Sim</option>
                        <option value="nao">Não</option>
                      </select>
                    ) : (
                      <input className="campo w-32" disabled={!podeGravar} aria-label={c.rotulo}
                             value={v == null ? "" : String(v)} inputMode={c.tipo === "int" ? "numeric" : undefined}
                             onChange={(e) => setValores({ ...valores, [c.chave]: e.target.value || null })} />
                    )}
                  </td>
                  <td className="text-[13px]">
                    {s ? <>{s.valor === true ? "Sim" : s.valor === false ? "Não" : String(s.valor)}
                      <span className="text-suave"> ({s.de} de {s.total})</span></> : <span className="text-suave">—</span>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {podeGravar && (
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn btn-secundario" onClick={usarSugestao}
                  disabled={!Object.keys(dados.sugestao).length}>Usar o que o PDV usa hoje</button>
          <button type="button" className="btn btn-primario" id="pdv-padroes-gravar" disabled={gravando}
                  onClick={() => void gravar()}>{gravando ? "Gravando…" : "Gravar padrões"}</button>
        </div>
      )}
    </div>
  );
}

/** 229: NCM e CEST vazios no produto ← o PDV (espelho de Produtos). Nunca sobrescreve; o diferente fica à vista. */
function NcmCestPeloPdv({ podeGravar }: { podeGravar: boolean }) {
  const aviso = useAviso();
  const [previa, setPrevia] = useState<CompletarFiscal | null>(null);
  const [confirmar, setConfirmar] = useState(false);
  const [gravando, setGravando] = useState(false);

  async function ver() {
    try { setPrevia(await completarFiscal(false)); }
    catch (e) { aviso.erro(e instanceof Error ? e.message : "Não foi possível conferir"); }
  }
  async function gravar() {
    setGravando(true);
    try {
      const r = await completarFiscal(true);
      aviso.sucesso(r.message);
      setConfirmar(false);
      setPrevia(await completarFiscal(false));
    } catch (e) { aviso.erro(e instanceof Error ? e.message : "Não foi possível gravar"); }
    finally { setGravando(false); }
  }

  return (
    <div className="flex flex-col gap-3" id="pdv-ncm-cest">
      <p className="max-w-2xl text-[14px] text-suave">
        Preenche o NCM e o CEST que estão VAZIOS no produto com o que o PDV tem (puxe os Produtos antes). O que já
        está preenchido e difere do PDV não é mudado — aparece aqui para conferir.
      </p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn btn-secundario" onClick={() => void ver()}>Conferir</button>
        {podeGravar && previa && (previa.ncm + previa.cest > 0) && (
          <button type="button" className="btn btn-primario" onClick={() => setConfirmar(true)}>Preencher</button>
        )}
      </div>
      {previa && <Aviso tipo={previa.ncm + previa.cest > 0 ? "info" : "ok"}>{previa.message}</Aviso>}
      {previa && previa.divergentes.length > 0 && (
        <div className="overflow-x-auto">
          <table className="tabela">
            <thead><tr><th>Produto</th><th>Campo</th><th>Aqui</th><th>No PDV</th></tr></thead>
            <tbody>
              {previa.divergentes.map((d) => (
                <tr key={`${d.id_produto}-${d.campo}`}>
                  <td><Link href={`/produtos/${d.id_produto}`} className="hover:underline">{d.nome}</Link></td>
                  <td>{d.campo}</td><td className="mono">{d.aqui}</td><td className="mono">{d.pdv}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {confirmar && previa && (
        <Confirmacao titulo="Preencher NCM e CEST pelo PDV?" rotuloConfirmar="Preencher" ocupado={gravando}
                     aoConfirmar={() => void gravar()} aoCancelar={() => setConfirmar(false)}>
          {previa.ncm} NCM e {previa.cest} CEST vazios recebem o valor do PDV. Nada já preenchido muda, e nada é
          gravado no PDV.
        </Confirmacao>
      )}
    </div>
  );
}
