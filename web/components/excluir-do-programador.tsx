"use client";

import { useRouter } from "next/navigation";
import { ReactNode, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Cartao, Confirmacao } from "@/components/ui";
import { useSessao } from "@/lib/sessao";

/**
 * O "Excluir" que só o PROGRAMADOR vê (pedido do dono, 10/12/2026: "para o usuario Marcelo Melz, que é o
 * programador/administrador, poderia colocar um botão excluir nas transferencias/solicitação/remessa" — testes feitos
 * na produção).
 *
 * 🔑 A trava é `usuarios.programador` (a mesma da Liberação de telas, 180), não chave de papel: nenhum administrador
 * da casa se dá isto. A API repete a trava; esconder aqui é só para não oferecer o que daria 403.
 * 🔑 Quem estorna o que foi lançado é a API: o razão continua append-only, só o registro de teste some.
 */
export default function ExcluirDoProgramador({ id, titulo, children, aoExcluir, depois }: {
  id: string;
  /** "Excluir a remessa", "Excluir a solicitação"… */
  titulo: string;
  /** O que acontece ao excluir, dito na confirmação. */
  children: ReactNode;
  aoExcluir: () => Promise<{ message: string }>;
  /** Para onde ir depois (o registro deixa de existir). */
  depois: string;
}) {
  const { eu } = useSessao();
  const aviso = useAviso();
  const router = useRouter();
  const [confirmando, setConfirmando] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  if (!eu?.programador) return null;

  async function excluir() {
    setOcupado(true);
    try {
      aviso.sucesso((await aoExcluir()).message);
      router.push(depois);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível excluir");
      setOcupado(false);
    }
  }

  return (
    <Cartao className="border-erro/30 print:hidden">
      <h2 className="text-[17px] font-semibold">{titulo}</h2>
      <p className="mt-1 max-w-[72ch] text-[14px] text-suave">
        Só o programador do sistema vê esta opção. Serve para tirar registros de teste: o que eles lançaram no
        estoque é estornado, e o registro some das listas.
      </p>
      <button type="button" className="btn btn-perigo mt-4" id={id} disabled={ocupado}
              onClick={() => setConfirmando(true)}>
        {titulo}
      </button>
      {confirmando && (
        <Confirmacao titulo={`${titulo}?`} rotuloConfirmar={titulo} perigo ocupado={ocupado}
                     aoCancelar={() => setConfirmando(false)} aoConfirmar={() => void excluir()}>
          {children}
          <p className="mt-2 text-[13.5px] text-suave">Não tem volta: o registro é apagado (a auditoria guarda quem excluiu).</p>
        </Confirmacao>
      )}
    </Cartao>
  );
}
