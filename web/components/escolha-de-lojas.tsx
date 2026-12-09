"use client";

import { corDaLoja } from "@/lib/escopo";
import { useSessao } from "@/lib/sessao";

/**
 * 🔑 "Ver: esta loja · outra loja · a rede" (09/12/2026, pedido do dono: *"uma opção para verificar por loja ou da
 * rede, e até verificar da loja que não está posicionado"*). Só muda o que ESTA tela consulta — o seletor do topo
 * (e onde se grava) continua na mesma loja. O valor é o `?lojas=` da API (`seguranca.lojas_da_consulta`):
 * "" = a loja do seletor, "todas" = a rede, ou o id de outra loja. Só aparece para quem enxerga mais de uma loja.
 */
export default function EscolhaDeLojas({ valor, aoMudar, vazio = "loja", rotulo = "Ver", comRede = true }: {
  valor: string; aoMudar: (v: string) => void;
  /** O que "" quer dizer nesta tela: a loja do seletor (o comum) ou a REDE (o painel da fidelidade, que sempre
      mostrou o programa inteiro). Na rede como padrão, escolher a loja atual vira o id dela, explícito. */
  vazio?: "loja" | "rede"; rotulo?: string;
  /** 🔑 (09/12/2026) Sem a opção "Rede" onde a tela é de uma loja só (a agenda de reservas). */
  comRede?: boolean;
}) {
  const { eu, unidade } = useSessao();
  const lojas = eu?.unidades ?? [];
  if (lojas.length < 2) return null;
  const ordem = [...lojas].sort((a, b) => Number(b.matriz) - Number(a.matriz) || a.id - b.id);
  const marcado = valor === "" ? (vazio === "rede" ? "todas" : String(unidade)) : valor;
  const opcoes = [
    ...ordem.map((l) => ({ v: String(l.id), rotulo: (l.apelido ?? l.nome) + (l.id === unidade ? " (atual)" : ""),
                           cor: corDaLoja(l.id, lojas).forte })),
    ...(comRede ? [{ v: "todas", rotulo: "Rede — todas", cor: "var(--color-tinta)" }] : []),
  ];
  return (
    <div className="block" role="group" aria-label="Ver qual loja">
      <span className="rotulo-campo">{rotulo}</span>
      <div className="mt-1.5 flex flex-wrap gap-1" id="escolha-lojas" data-escolha-lojas={marcado}>
        {opcoes.map((o) => {
          const ativo = o.v === marcado;
          return (
            <button key={o.v} type="button" data-escolha-loja={o.v} aria-pressed={ativo}
                    className={`btn px-3 py-1.5 text-[13px] ${ativo ? "btn-primario" : "btn-secundario"}`}
                    style={ativo ? { background: o.cor, borderColor: o.cor } : undefined}
                    onClick={() => aoMudar(vazio === "rede" ? (o.v === "todas" ? "" : o.v)
                                                            : (o.v === String(unidade) ? "" : o.v))}>
              <span aria-hidden style={{ color: ativo ? "inherit" : o.cor }}>{o.v === "todas" ? "◎" : "●"}</span> {o.rotulo}
            </button>
          );
        })}
      </div>
    </div>
  );
}
