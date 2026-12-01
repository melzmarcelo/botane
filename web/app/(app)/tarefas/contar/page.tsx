"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Aviso, Carregando, Vazio } from "@/components/ui";
import { type Contagem, listarContagens } from "@/lib/contagem";
import { plural } from "@/lib/numeros";

import { Grupo, Opcao, TelaTarefa } from "../pecas";

/** As contagens que esta pessoa pode fazer: as abertas. As encerradas ficam no histórico (172). */
export default function PaginaContar() {
  const router = useRouter();
  const [lista, setLista] = useState<Contagem[] | null>(null);
  const [antigas, setAntigas] = useState<Contagem[] | null>(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    listarContagens(true).then(setLista)
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar"));
  }, []);

  const historico = () => listarContagens(false)
    .then((l) => setAntigas(l.filter((i) => i.status !== "ABERTO")))
    .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar"));
  const dia = (d: string) => new Date(`${d}T12:00`).toLocaleDateString("pt-BR");

  return (
    <TelaTarefa titulo="O que você vai contar?">
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!lista ? (erro ? null : <Carregando />) : !lista.length ? (
        <Vazio>Nenhuma contagem aberta agora. Quem abre é o gestor.</Vazio>
      ) : lista.map((i) => {
        const faltam = i.total_itens - i.contados;
        return (
          <Opcao key={i.id} data-contagem={i.id} titulo={i.nome || i.local}
                 detalhe={`${dia(i.data)} · ${faltam ? `faltam ${plural(faltam, "produto", "produtos")}` : "tudo contado"}`}
                 onClick={() => router.push(`/tarefas/contar/${i.id}`)} />
        );
      })}
      {!antigas ? (
        <button type="button" className="btn btn-terciario self-start" onClick={() => void historico()}>
          Histórico
        </button>
      ) : (
        <Grupo titulo="Histórico">
          {!antigas.length && <p className="text-[14px] text-suave">Nenhuma contagem encerrada.</p>}
          {antigas.map((i) => (
            <Opcao key={i.id} titulo={i.nome || i.local}
                   detalhe={`${dia(i.data)} · ${i.status === "FECHADO" ? "fechada" : "cancelada"}`}
                   onClick={() => router.push(`/inventario/${i.id}`)} />
          ))}
        </Grupo>
      )}
    </TelaTarefa>
  );
}
