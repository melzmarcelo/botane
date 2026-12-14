"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import IncluirProduto from "@/app/(app)/inventario/[id]/incluir-produto";
import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Vazio } from "@/components/ui";
import { api } from "@/lib/api";
import type { UnidadeMedida } from "@/lib/cadastros";
import {
  abrirContagem, avisarTermino, chaveDoItem, type Contagem, type ItemDaContagem, type Parcela,
  unidadesDeContar,
} from "@/lib/contagem";
import { useFilaDaContagem } from "@/lib/fila-contagem";
import { plural, qtd, textoParaNumero } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import { casaBusca } from "@/lib/texto";

import { BotaoPrincipal, Grupo, Opcao, Pronto, Quantidade, TelaTarefa } from "../../pecas";

/**
 * Contar, um produto por vez: o número, e "Próximo" grava e avança (172).
 *
 * 🔑 "Não tem" (grava zero) e "Pular" (não contou) são botões diferentes: campo em branco nunca
 * vira zero. 🔑 Quem FECHA e acerta o estoque continua sendo o gestor; aqui a pessoa só avisa
 * que terminou. A fila que aguenta falta de internet é `useFilaDaContagem`.
 */
const parcelasDe = (i: ItemDaContagem): Parcela[] =>
  i.parcelas?.length ? i.parcelas.map((x) => ({ qtd: String(Number(x.qtd)).replace(".", ","), um: x.um }))
    : [{ qtd: String(i.qtd_informada ?? i.qtd_contada ?? "") === "" ? ""
           : String(Number(i.qtd_informada ?? i.qtd_contada)).replace(".", ","),
         um: i.um_informada ?? i.um_estoque ?? "" }];

export default function PaginaContarProdutos() {
  const { id } = useParams<{ id: string }>();
  const { eu } = useSessao();
  const aviso = useAviso();
  const [c, setC] = useState<Contagem | null>(null);
  const [ums, setUms] = useState<UnidadeMedida[]>([]);
  const [erro, setErro] = useState("");
  const [atual, setAtual] = useState<string | null>(null);
  const [parcelas, setParcelas] = useState<Parcela[]>([]);
  const [pulados, setPulados] = useState<Set<string>>(new Set());
  const [vendoLista, setVendoLista] = useState(false);
  const [busca, setBusca] = useState("");
  const [incluindo, setIncluindo] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const [feito, setFeito] = useState("");

  const aoGravar = useCallback((itens: ItemDaContagem[], contados: number, total_itens: number) => {
    const novos = new Map(itens.map((i) => [chaveDoItem(i), i]));
    setC((x) => x && { ...x, contados, total_itens, itens: x.itens.map((i) => novos.get(chaveDoItem(i)) ?? i) });
  }, []);
  const { fila, semRede, semGuardar, por, descartar, usarOMeu } = useFilaDaContagem(id, eu?.id ?? 0, aoGravar);

  const carregar = useCallback(async () => {
    try {
      setC(await abrirContagem(id));
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, [id]);
  useEffect(() => {
    void carregar();
    api.get<UnidadeMedida[]>("/unidades-medida").then(setUms).catch(() => {});
  }, [carregar]);

  // Contado é o que o servidor tem OU o que já está no aparelho esperando sair.
  const contado = useCallback((i: ItemDaContagem) => i.qtd_contada !== null || !!fila[chaveDoItem(i)], [fila]);
  // ⚠️ O pulado volta no FIM da volta, e não logo em seguida.
  const faltam = useMemo(() => {
    const f = (c?.itens ?? []).filter((i) => !contado(i));
    return [...f.filter((i) => !pulados.has(chaveDoItem(i))), ...f.filter((i) => pulados.has(chaveDoItem(i)))];
  }, [c, contado, pulados]);

  const abrir = useCallback((i: ItemDaContagem | null) => {
    setAtual(i ? chaveDoItem(i) : null);
    if (!i) return setParcelas([]);
    const guardado = fila[chaveDoItem(i)]?.envio.parcelas;
    setParcelas(guardado?.length
      ? guardado.map((p) => ({ qtd: String(p.qtd).replace(".", ","), um: p.um ?? i.um_estoque ?? "" }))
      : parcelasDe(i));
  }, [fila]);

  // Abre no primeiro que falta, uma vez só: depois, quem anda são os botões.
  const [comecou, setComecou] = useState(false);
  useEffect(() => {
    if (!c || comecou) return;
    setComecou(true);
    abrir(faltam[0] ?? null);
  }, [c, comecou, faltam, abrir]);

  if (erro && !c) return <TelaTarefa titulo="Contar" voltar="/tarefas/contar"><Aviso tipo="erro">{erro}</Aviso></TelaTarefa>;
  if (!c) return <Carregando />;

  if (feito) {
    return (
      <TelaTarefa titulo="Contar" voltar="/tarefas/contar">
        <Pronto mensagem={feito}>
          <button type="button" className="link-voltar min-h-[52px] self-start" onClick={() => setFeito("")}>
            Volta para a contagem
          </button>
        </Pronto>
      </TelaTarefa>
    );
  }

  const esperando = Object.values(fila).filter((x) => !x.conflito && !x.problema).length;
  const decidir = Object.entries(fila).filter(([, x]) => x.conflito || x.problema);
  const item = c.itens.find((i) => chaveDoItem(i) === atual) ?? null;
  const prontos = c.itens.filter(contado).length;
  const varios = new Set(c.itens.map((i) => i.id_local)).size > 1;

  const avancar = (de: ItemDaContagem) => {
    const proximo = faltam.find((i) => chaveDoItem(i) !== chaveDoItem(de)) ?? null;
    setBusca("");
    abrir(proximo);
    if (!proximo) setVendoLista(true);
    window.scrollTo({ top: 0 });
  };
  const gravar = (i: ItemDaContagem, ps: { qtd: number; um: string | null }[]) => {
    por(i.produto, { id_produto: i.id_produto, id_local: i.id_local, parcelas: ps, conferir: true,
                     visto: i.qtd_contada === null ? null : Number(i.qtd_contada) });
    setPulados((p) => { const n = new Set(p); n.delete(chaveDoItem(i)); return n; });
    avancar(i);
  };

  const terminar = async () => {
    setOcupado(true);
    try {
      setFeito((await avisarTermino(id)).message);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível avisar");
    } finally {
      setOcupado(false);
    }
  };

  // ⚠️ `semRede` sozinho não basta: sem nada esperando, está tudo gravado.
  const sinal = semGuardar ? { texto: "Este aparelho não guarda os números. Não feche a tela.", classe: "text-erro" }
    : esperando ? { texto: semRede ? `Esperando internet: ${esperando}` : `Gravando: ${esperando}`, classe: "text-alerta" }
      : decidir.length ? { texto: `Para resolver: ${decidir.length}`, classe: "text-erro" }
        : { texto: "Tudo gravado", classe: "text-erva" };

  const cabecalho = (
    <>
      <div className="flex items-center justify-between gap-3 text-[15px]">
        <span id="contar-andamento"><b className="mono">{prontos}</b> de <b className="mono">{c.total_itens}</b></span>
        <span id="contar-sinal" role="status" className={`font-semibold ${sinal.classe}`}>{sinal.texto}</span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-superficie2">
        <div className="h-full bg-erva transition-all"
             style={{ width: `${c.total_itens ? (prontos / c.total_itens) * 100 : 0}%` }} />
      </div>
      {decidir.map(([chave, x]) => (
        <section key={chave} className="flex flex-col gap-3 rounded-xl bg-alerta-claro p-4" data-resolver={chave}>
          <p className="text-[15px]">
            <b>{x.conflito ?? `${x.nome}: ${x.problema}`}</b>
            {x.conflito && <> Você contou {x.envio.parcelas.map((p) => `${qtd(p.qtd)} ${p.um ?? ""}`).join(" + ")}.</>}
          </p>
          <div className="grid grid-cols-2 gap-2">
            <button type="button" className="btn btn-secundario" data-descartar={chave}
                    onClick={() => { descartar(chave); void carregar(); }}>
              {x.conflito ? "Deixar o que está" : "Descartar o meu"}
            </button>
            {x.conflito ? (
              <button type="button" className="btn btn-primario" data-usar-meu={chave} onClick={() => usarOMeu(chave)}>
                Usar o meu
              </button>
            ) : (
              <button type="button" className="btn btn-primario"
                      onClick={() => {
                        const i = c.itens.find((y) => chaveDoItem(y) === chave);
                        if (i) { abrir(i); setVendoLista(false); }
                      }}>
                Corrigir
              </button>
            )}
          </div>
        </section>
      ))}
    </>
  );

  if (c.status !== "ABERTO") {
    return (
      <TelaTarefa titulo={c.nome || c.local} voltar="/tarefas/contar">
        <Aviso tipo="info">Esta contagem já foi encerrada.</Aviso>
        {!!decidir.length && cabecalho}
      </TelaTarefa>
    );
  }

  if (vendoLista || !item) {
    const achados = c.itens.filter((i) => casaBusca(`${i.produto} ${i.codigo ?? ""}`, busca));
    const mostra = busca ? achados : faltam;
    // Uma parte por local · setor · categoria, na ordem em que aparecem: é a ordem de andar pelas prateleiras
    // (🔑 14/12/2026, dono: "ordenar por local de estoque, setor, categoria e produto").
    // ⚠️ O limite de 60 é da lista inteira, e não de cada grupo.
    const porLocal = new Map<string, ItemDaContagem[]>();
    for (const i of mostra.slice(0, 60)) {
      const onde = [varios ? (i.local ?? "Sem local") : null, i.setor ?? "Sem setor", i.categoria ?? "Sem categoria"]
        .filter(Boolean).join(" · ");
      porLocal.set(onde, [...(porLocal.get(onde) ?? []), i]);
    }
    return (
      <TelaTarefa titulo={c.nome || c.local} voltar="/tarefas/contar" rodape={
        <BotaoPrincipal id="contar-terminei" ocupado={ocupado}
                        // ⚠️ Avisar antes de tudo sair faria o gestor fechar sem estes números.
                        disabled={!!esperando || !!decidir.length || !prontos}
                        onClick={() => void terminar()}>
          {decidir.length ? "Resolva o que está acima" : esperando ? "Esperando gravar…" : "Terminei"}
        </BotaoPrincipal>
      }>
        {cabecalho}
        <label>
          <span className="rotulo-campo">Achar produto</span>
          <input id="contar-busca" type="search" className="campo mt-1 h-[52px]" autoComplete="off"
                 placeholder="nome ou código" value={busca} onChange={(e) => setBusca(e.target.value)} />
        </label>
        <button type="button" className="btn btn-secundario min-h-[48px]" onClick={() => setIncluindo(true)}>
          Achei um produto que não está na lista
        </button>
        {!mostra.length && (
          <Vazio>{busca ? `Nenhum produto com “${busca}”.` : "Tudo contado. Toque em “Terminei”."}</Vazio>
        )}
        {!!mostra.length && (
          <Grupo titulo={busca ? "Encontrados" : `Falta contar ${plural(mostra.length, "produto", "produtos")}`}>
            {[...porLocal].map(([onde, itens]) => (
              <div key={onde} className="flex flex-col gap-2" data-local-da-lista={onde || undefined}>
                {onde && <h3 className="mt-2 text-[14px] font-bold text-erva">{onde}</h3>}
                {itens.map((i) => (
                  <Opcao key={chaveDoItem(i)} data-contar={chaveDoItem(i)} titulo={i.produto}
                         detalhe={[contado(i) ? "já contado" : null,
                           pulados.has(chaveDoItem(i)) ? "pulado" : null].filter(Boolean).join(" · ") || undefined}
                         onClick={() => { abrir(i); setVendoLista(false); setBusca(""); }} />
                ))}
              </div>
            ))}
            {mostra.length > 60 && (
              <p className="text-[14px] text-suave">Há mais {mostra.length - 60}. Escreva o nome para achar.</p>
            )}
          </Grupo>
        )}
        {incluindo && (
          <IncluirProduto<Contagem> idInventario={id} locais={c.locais_da_contagem ?? []}
            aoFechar={() => setIncluindo(false)}
            aoIncluir={(nova) => {
              const antes = new Set(c.itens.map(chaveDoItem));
              setC(nova);
              setIncluindo(false);
              const incluido = nova.itens.find((i) => !antes.has(chaveDoItem(i)));
              if (incluido) { abrir(incluido); setVendoLista(false); }
            }} />
        )}
      </TelaTarefa>
    );
  }

  const unidades = unidadesDeContar(item, ums);
  const fator = (um: string) => unidades.find((u) => u.um === um.toUpperCase())?.fator ?? 1;
  const cheias = parcelas.map((p) => ({ n: textoParaNumero(p.qtd), um: p.um })).filter((p) => p.n !== null);
  const total = cheias.reduce((s, p) => s + p.n! * fator(p.um), 0);
  const temConta = cheias.length > 1 || cheias.some((p) => fator(p.um) !== 1);
  const livre = unidades.find((u) => !parcelas.some((p) => p.um.toUpperCase() === u.um))?.um;
  const mudar = (k: number, parte: Partial<Parcela>) =>
    setParcelas(parcelas.map((p, j) => (j === k ? { ...p, ...parte } : p)));

  return (
    <TelaTarefa titulo={item.produto} voltar="/tarefas/contar" rodape={
      <>
        <BotaoPrincipal id="contar-proximo" disabled={!cheias.length}
                        onClick={() => gravar(item, cheias.map((p) => ({ qtd: p.n!, um: p.um || null })))}>
          Próximo
        </BotaoPrincipal>
        <div className="grid grid-cols-2 gap-2">
          <button type="button" className="btn btn-secundario min-h-[48px]" id="contar-nao-tem"
                  onClick={() => gravar(item, [{ qtd: 0, um: item.um_estoque }])}>
            Não tem
          </button>
          <button type="button" className="btn btn-secundario min-h-[48px]" id="contar-pular"
                  onClick={() => { setPulados((p) => new Set(p).add(chaveDoItem(item))); avancar(item); }}>
            Pular
          </button>
        </div>
      </>
    }>
      {cabecalho}
      <p className="text-[15px] text-suave" id="contar-onde">
        {item.local && <b className="text-erva">{item.local}</b>}{item.codigo ? ` · ${item.codigo}` : ""}
      </p>
      {item.qtd_contada !== null && item.contado_por && (
        <p className="text-[14px] text-suave">Já contado por {item.contado_por}. Um número novo troca este.</p>
      )}
      <form key={atual} className="flex flex-col gap-3" data-contando={atual ?? ""}
            onSubmit={(e) => {
              // O "Ir" do teclado do celular faz o mesmo que o botão.
              e.preventDefault();
              if (cheias.length) gravar(item, cheias.map((p) => ({ qtd: p.n!, um: p.um || null })));
            }}>
        {parcelas.map((p, k) => (
          <div key={k} className="flex flex-wrap items-center gap-2">
            <Quantidade rotulo={k ? `Mais (parte ${k + 1})` : "Quanto tem?"} autoFocus={k === 0}
                        valor={p.qtd} aoMudar={(v) => mudar(k, { qtd: v })} />
            {unidades.length > 1 ? (
              <div className="w-[96px]">
                <select className="campo h-[52px]" aria-label={k ? `Unidade da parte ${k + 1}` : "Unidade"}
                        value={p.um.toUpperCase()} onChange={(e) => mudar(k, { um: e.target.value })}>
                  {unidades.map((u) => <option key={u.um} value={u.um}>{u.um}</option>)}
                </select>
              </div>
            ) : <b className="text-[17px]">{p.um}</b>}
            {k > 0 && (
              <button type="button" className="btn btn-terciario"
                      onClick={() => setParcelas(parcelas.filter((_, j) => j !== k))}>
                Tirar
              </button>
            )}
          </div>
        ))}
        {/* ⚠️ Botão escondido: sem um "submit" no formulário, o Enter com dois campos não envia. */}
        <button type="submit" className="sr-only" tabIndex={-1} aria-hidden>Próximo</button>
      </form>
      {temConta && (
        <p className="text-[17px] font-bold" id="contar-total">= {qtd(total)} {item.um_estoque}</p>
      )}
      {livre && parcelas.length < 8 && (
        <button type="button" className="btn btn-terciario self-start" id="contar-somar"
                onClick={() => setParcelas([...parcelas, { qtd: "", um: livre }])}>
          + Somar em outra unidade
        </button>
      )}
      <button type="button" className="btn btn-terciario self-start" id="contar-lista"
              onClick={() => setVendoLista(true)}>
        Ver a lista, ou terminar
      </button>
    </TelaTarefa>
  );
}
