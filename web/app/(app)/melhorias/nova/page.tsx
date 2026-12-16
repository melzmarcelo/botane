"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import { EscolhaDeAnexos } from "@/components/anexos-financeiro";
import { useAviso } from "@/components/aviso-flutuante";
import CabecalhoTela from "@/components/cabecalho-tela";
import { Aviso, Campo, Cartao } from "@/components/ui";
import {
  PRIORIDADES, TIPOS, abrirMelhoria, anexarNaMelhoria, type Prioridade, type TipoMelhoria,
} from "@/lib/melhorias";
import { MENU, telasDisponiveis } from "@/lib/menu";
import { useSessao } from "@/lib/sessao";

/**
 * Novo pedido de melhoria (15/12/2026). A tela vem do MENU (o mesmo que a pessoa vê), para o pedido dizer onde é sem
 * ninguém precisar adivinhar; processo novo não tem tela. Fotos e PDFs vão junto, já na abertura.
 */
const DICA_TEXTO: Record<TipoMelhoria, string> = {
  ERRO: "O que você fez, o que esperava e o que aconteceu. Se apareceu mensagem, copie ou mande a foto da tela.",
  AJUSTE: "O que está hoje e como deveria ficar. Se for de um campo ou coluna, diga qual.",
  MELHORIA: "O que você quer que a tela passe a fazer, e para quê (que trabalho isso poupa).",
  PROCESSO: "Como a rotina é feita hoje (planilha, papel, WhatsApp), quem faz, com que frequência, e o que precisa sair no fim.",
};

export default function NovaMelhoria() {
  const router = useRouter();
  const aviso = useAviso();
  const [tipo, setTipo] = useState<TipoMelhoria>("AJUSTE");
  const [titulo, setTitulo] = useState("");
  const [descricao, setDescricao] = useState("");
  const [tela, setTela] = useState("");
  const [prioridade, setPrioridade] = useState<Prioridade>("NORMAL");
  const [arquivos, setArquivos] = useState<File[]>([]);
  const [erro, setErro] = useState("");
  const [enviando, setEnviando] = useState(false);

  // 🔑 Melhoria #4 (16/12/2026, pedido do dono): "mostrar somente as ativas" — só as telas que esta pessoa vê no
  // menu dela (permissão, telas liberadas, PDV, reservas), a mesma regra do menu e da busca de telas.
  const { eu, pode } = useSessao();
  const telas = useMemo(() => {
    const visiveis = new Set(telasDisponiveis({
      pode, enviaAoPdv: !!eu?.enviar_ao_pdv, variasLojas: (eu?.unidades.length ?? 0) > 1,
      temReservas: !!eu?.reservas_ligado, programador: false,
      desligadas: new Set(eu?.telas_desligadas ?? []),
    }).map((i) => i.href));
    return MENU.map((g) => ({ grupo: g.grupo, itens: g.itens.filter((i) => visiveis.has(i.href)) }))
      .filter((g) => g.itens.length);
  }, [pode, eu]);
  const nomeDa = (href: string) => {
    for (const g of MENU) {
      const i = g.itens.find((x) => x.href === href);
      if (i) return `${g.grupo} ▸ ${i.nome}`;
    }
    return href === "/" ? "Início" : null;
  };

  async function enviar(e: React.FormEvent) {
    e.preventDefault();
    if (titulo.trim().length < 3) return setErro("Escreva em uma linha o que é a tarefa.");
    if (descricao.trim().length < 3) return setErro("Conte o que precisa, com o máximo de detalhe que puder.");
    if (tipo !== "PROCESSO" && !tela) return setErro("Escolha a tela (ou Outra / várias telas).");
    setErro("");
    setEnviando(true);
    try {
      const href = tela && tela !== "-" ? tela : null;
      const r = await abrirMelhoria({
        tipo, titulo: titulo.trim(), descricao: descricao.trim(), prioridade,
        tela: href, tela_nome: href ? nomeDa(href) : tela === "-" ? "Várias telas / geral" : null,
      });
      if (arquivos.length) {
        const falhas = await anexarNaMelhoria(r.id, arquivos);
        if (falhas.length) aviso.erro(`Tarefa aberta, mas estes arquivos não foram: ${falhas.join("; ")}`);
      }
      aviso.sucesso(r.message);
      router.push(`/melhorias/${r.id}`);
    } catch (e2) {
      setErro(e2 instanceof Error ? e2.message : "Não foi possível abrir a tarefa");
      setEnviando(false);
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <CabecalhoTela caminho="Administração ▸ Melhorias" titulo="Nova tarefa"
                     explica="Conte o que precisa mudar. Quanto mais detalhe e foto, mais rápido sai."
                     acoes={<Link href="/melhorias" className="btn">Voltar</Link>} />
      <form onSubmit={enviar} className="flex max-w-3xl flex-col gap-4" id="melhoria-form">
        <Cartao>
          <div className="flex flex-col gap-4">
            <div>
              <span className="rotulo-campo">O que é</span>
              <div className="mt-1.5 grid gap-2 sm:grid-cols-2" role="radiogroup" id="melhoria-tipo">
                {TIPOS.map((t) => (
                  <button key={t.v} type="button" role="radio" aria-checked={tipo === t.v} data-tipo={t.v}
                          onClick={() => setTipo(t.v)}
                          className={`rounded-xl border-[1.5px] px-3 py-2.5 text-left ${tipo === t.v
                            ? "border-erva bg-erva/5" : "border-linha hover:border-suave"}`}>
                    <span className="block font-semibold">{t.r}</span>
                    <span className="block text-[13px] text-suave">{t.dica}</span>
                  </button>
                ))}
              </div>
            </div>

            {tipo !== "PROCESSO" ? (
              <Campo rotulo="Tela">
                <select className="campo" id="melhoria-tela" value={tela} onChange={(e) => setTela(e.target.value)}>
                  <option value="">Escolha a tela…</option>
                  <option value="/">Início</option>
                  {telas.map((g) => (
                    <optgroup key={g.grupo} label={g.grupo}>
                      {g.itens.map((i) => <option key={i.href} value={i.href}>{i.nome}</option>)}
                    </optgroup>
                  ))}
                  <option value="-">Outra / várias telas</option>
                </select>
              </Campo>
            ) : (
              <Campo rotulo="Tela" opcional dica="Se o processo novo nasce perto de uma tela que existe, diga qual.">
                <select className="campo" id="melhoria-tela" value={tela} onChange={(e) => setTela(e.target.value)}>
                  <option value="">Nenhuma (processo novo)</option>
                  {telas.map((g) => (
                    <optgroup key={g.grupo} label={g.grupo}>
                      {g.itens.map((i) => <option key={i.href} value={i.href}>{i.nome}</option>)}
                    </optgroup>
                  ))}
                </select>
              </Campo>
            )}

            <Campo rotulo="Título" dica="Uma linha. Ex.: “Ordem de compra não mostra o fornecedor no PDF”.">
              <input className="campo" id="melhoria-titulo" maxLength={160} value={titulo}
                     onChange={(e) => setTitulo(e.target.value)} />
            </Campo>
            <Campo rotulo="Descrição" dica={DICA_TEXTO[tipo]}>
              <textarea className="campo" id="melhoria-descricao" rows={8} value={descricao}
                        onChange={(e) => setDescricao(e.target.value)} />
            </Campo>
            <Campo rotulo="Prioridade">
              <select className="campo max-w-xs" id="melhoria-prioridade" value={prioridade}
                      onChange={(e) => setPrioridade(e.target.value as Prioridade)}>
                {PRIORIDADES.map((p) => <option key={p.v} value={p.v}>{p.r}</option>)}
              </select>
            </Campo>
            <div>
              <span className="rotulo-campo">Fotos e arquivos</span>
              <div className="mt-1.5">
                <EscolhaDeAnexos id="melhoria-anexos" arquivos={arquivos} aoMudar={setArquivos} />
              </div>
            </div>
          </div>
        </Cartao>
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        <div className="flex gap-2">
          <button type="submit" className="btn btn-primario" id="melhoria-enviar" disabled={enviando}>
            {enviando ? "Abrindo…" : "Abrir tarefa"}
          </button>
          <Link href="/melhorias" className="btn">Cancelar</Link>
        </div>
      </form>
    </div>
  );
}
