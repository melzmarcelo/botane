"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";

import ExplicaTela from "@/components/explica-tela";
import { Cartao, Vazio } from "@/components/ui";
import { useSessao } from "@/lib/sessao";

import TransferenciaEmLote from "../transferencia-lote";

/**
 * Estoque ▸ Transferências ▸ Nova: o local que recebe (uma vez), os produtos e, em cada um, de onde sai e quanto.
 * Feita, volta para a lista, onde ela aparece em cima.
 */
export default function PaginaNovaTransferencia() {
  const router = useRouter();
  const { pode } = useSessao();

  return (
    <div className="flex flex-col gap-6">
      <header>
        <p className="rotulo">
          <Link href="/estoque/transferencias" className="link-acao">Transferências</Link>
        </p>
        <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">Nova transferência</h1>
        <ExplicaTela>
          Escolha o local que vai receber, inclua os produtos e diga, em cada um, de onde sai e quanto. Cada produto
          mostra só os locais onde tem saldo; o mesmo produto pode sair de mais de um local. Entra tudo ou nada.
        </ExplicaTela>
      </header>
      {pode("estoque.transferencias") ? (
        <TransferenciaEmLote aoLancar={() => router.push("/estoque/transferencias")} />
      ) : (
        <Cartao><Vazio>Você não tem permissão para transferir.</Vazio></Cartao>
      )}
    </div>
  );
}
