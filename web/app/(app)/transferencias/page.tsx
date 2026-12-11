"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { Carregando } from "@/components/ui";

/**
 * 209 (11/12/2026, pedido do dono: "tudo na tela de solicitação, remessa vira um status"): a lista de remessas
 * mora agora na aba Remessas da tela de solicitações. Este endereço continua existindo (links salvos, avisos de
 * WhatsApp antigos) e leva para lá. A página de CADA remessa (`/transferencias/[id]`) continua.
 */
export default function Remessas() {
  const router = useRouter();
  useEffect(() => {
    router.replace("/estoque/solicitacoes?aba=REMESSAS");
  }, [router]);
  return <Carregando />;
}
