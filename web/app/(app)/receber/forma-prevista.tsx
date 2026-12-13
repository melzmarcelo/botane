"use client";

import { Campo } from "@/components/ui";
import type { FormaPagamento, Formas } from "@/lib/receber";

/**
 * 🔑 A forma combinada do lote, já na geração (212, pedido do dono, 13/12/2026: *"adicionar a
 * Forma de pagamento, e qual for pix, habilita um campo para informar a chave, caso a pessoa
 * tenha, preencha deixando alterar"*). Fica em `forma_prevista` e sugere a forma na baixa — a
 * `forma_pagamento` continua sendo a da BAIXA.
 * ⚠️ A chave digitada só aparece com UMA pessoa; com várias, cada lote leva a chave do cadastro
 * da sua pessoa (a API resolve).
 */
export default function FormaPrevista({ formas, forma, chave, umaPessoa, aoMudarForma, aoMudarChave }: {
  formas: Formas | undefined;
  forma: FormaPagamento | "";
  chave: string;
  umaPessoa: boolean;
  aoMudarForma: (f: FormaPagamento | "") => void;
  aoMudarChave: (c: string) => void;
}) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <Campo rotulo="Forma de pagamento" opcional>
        <select className="campo" id="receber-forma" value={forma}
                onChange={(e) => aoMudarForma(e.target.value as FormaPagamento | "")}>
          <option value="">Não informada</option>
          {formas && (Object.keys(formas) as FormaPagamento[]).map((f) => (
            <option key={f} value={f}>{formas[f]}</option>
          ))}
        </select>
      </Campo>
      {forma === "PIX" && (umaPessoa ? (
        <Campo rotulo="Chave Pix" opcional dica="vem do cadastro da pessoa; trocar aqui vale só para este lote">
          <input className="campo" id="receber-chave-pix" maxLength={140}
                 placeholder="CPF, CNPJ, e-mail, telefone ou chave aleatória"
                 value={chave} onChange={(e) => aoMudarChave(e.target.value)} />
        </Campo>
      ) : (
        <p className="self-end pb-2 text-[13px] text-suave" id="receber-chave-varias">
          Cada lote leva a chave Pix do cadastro da sua pessoa.
        </p>
      ))}
    </div>
  );
}
