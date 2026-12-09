"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

import { Carregando } from "@/components/ui";

/**
 * 🔑 (09/12/2026, pedido do dono) A tela de WhatsApp virou **Notificações** (`/notificacoes`): WhatsApp e e-mail.
 * O endereço antigo continua valendo — favorito, link antigo e o texto de modelos da Meta levam ao mesmo lugar, com a
 * mesma loja e aba (`?loja=`, `?aba=`).
 */
export default function WhatsappAntigo() {
  const router = useRouter();
  useEffect(() => {
    router.replace(`/notificacoes${window.location.search}`);
  }, [router]);
  return <Carregando />;
}
