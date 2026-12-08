"use client";

import { useEffect, useState } from "react";

import { Aviso, Cartao, Etiqueta } from "@/components/ui";
import { buscarClientesParaSelos, type ClienteParaSelos } from "@/lib/fidelidade";

/**
 * 🔑 (08/12/2026, pedido do dono: "poder adicionar selos de fidelidade para qualquer usuário, não somente
 * participantes") Busca no cadastro inteiro de clientes; escolher abre a mesma ficha, onde se dão os selos.
 * O primeiro selo faz dele participante.
 */
export default function SelosParaQualquerCliente({ aoAbrir }: { aoAbrir: (id: number) => void }) {
  const [busca, setBusca] = useState("");
  const [achados, setAchados] = useState<ClienteParaSelos[] | null>(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    const termo = busca.trim();
    if (termo.length < 2) {
      setAchados(null);
      return;
    }
    let vivo = true;
    const t = setTimeout(() => {
      buscarClientesParaSelos(termo)
        .then((r) => vivo && (setAchados(r), setErro("")))
        .catch((e) => vivo && setErro(e instanceof Error ? e.message : "Falha na busca"));
    }, 300);
    return () => {
      vivo = false;
      clearTimeout(t);
    };
  }, [busca]);

  return (
    <Cartao titulo="Dar selos a qualquer cliente">
      <p className="mb-2 text-[13px] text-suave">
        Para quem ainda não participa: busque no cadastro de clientes e abra a ficha para lançar os selos.
      </p>
      <input id="selos-qualquer-busca" className="campo" placeholder="nome ou telefone do cliente"
             value={busca} onChange={(e) => setBusca(e.target.value)} />
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {achados && (
        achados.length ? (
          <ul className="mt-2 flex flex-col gap-1" id="selos-qualquer-lista">
            {achados.map((c) => (
              <li key={c.id}>
                <button type="button" className="btn btn-secundario w-full justify-between text-left"
                        data-cliente={c.id} onClick={() => aoAbrir(c.id)}>
                  <span>{c.nome} <span className="mono text-[12px] text-suave">{c.telefone}</span></span>
                  {c.participa ? <Etiqueta cor="erva">participa</Etiqueta> : <Etiqueta>ainda não participa</Etiqueta>}
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 text-[13px] text-suave">Nenhum cliente com esse nome ou telefone.</p>
        )
      )}
    </Cartao>
  );
}
