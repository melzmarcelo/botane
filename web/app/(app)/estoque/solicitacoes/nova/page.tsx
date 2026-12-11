"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { Carregando } from "@/components/ui";

/** 209: pedir agora é pelo quadro da própria tela de solicitações (o mesmo jeito da ordem de compra). */
export default function NovaSolicitacao() {
  const router = useRouter();
  useEffect(() => {
    router.replace("/estoque/solicitacoes");
  }, [router]);
  return <Carregando />;
}
