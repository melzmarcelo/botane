"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

/**
 * 🔑 1.5.09 (17/12/2026, dono: "só um salvar por página… inclusive como fez o produto"). Uma tela com UM Salvar mas
 * com partes que gravam por rota própria (unidades de compra, validades, códigos…): cada parte se INSCREVE aqui com
 * "tenho alteração?" e "como me gravar". O Salvar do rodapé grava o principal e depois cada parte alterada — e a
 * parte, vendo que há quem a grave (`useParteQueGrava` devolve `true`), esconde o botão dela.
 * ⚠️ Fora de um `PartesQueGravam` (a parte usada sozinha em outra tela), nada muda: o botão próprio continua.
 */
type Parte = { alterada: boolean; salvar: () => Promise<boolean> };
type Registro = { registrar: (id: string, parte: Parte | null) => void };

const Contexto = createContext<Registro | null>(null);
export const PartesQueGravam = Contexto.Provider;

/** Na TELA: o registro a pôr no `PartesQueGravam`, quantas partes estão alteradas e o "grave todas". */
export function useRegistroDePartes() {
  const partes = useRef(new Map<string, Parte>());
  const [alteradas, setAlteradas] = useState(0);
  const registrar = useCallback((id: string, parte: Parte | null) => {
    if (parte) partes.current.set(id, parte);
    else partes.current.delete(id);
    setAlteradas([...partes.current.values()].filter((p) => p.alterada).length);
  }, []);
  /** Grava, uma a uma, as partes com alteração. `true` se todas gravaram. */
  const salvarPartes = useCallback(async () => {
    let tudoCerto = true;
    for (const p of [...partes.current.values()]) {
      if (p.alterada) tudoCerto = (await p.salvar()) && tudoCerto;
    }
    return tudoCerto;
  }, []);
  const registro = useMemo<Registro>(() => ({ registrar }), [registrar]);
  return { registro, alteradas, salvarPartes };
}

/**
 * Na PARTE: inscreve-se. `salvar` devolve `true` quando gravou. Devolve `true` se a tela grava por ela — aí a parte
 * esconde o botão próprio.
 */
export function useParteQueGrava(id: string, alterada: boolean, salvar: () => Promise<boolean>): boolean {
  const ctx = useContext(Contexto);
  const ultima = useRef(salvar);
  useEffect(() => { ultima.current = salvar; });
  useEffect(() => {
    ctx?.registrar(id, { alterada, salvar: () => ultima.current() });
  }, [ctx, id, alterada]);
  useEffect(() => () => ctx?.registrar(id, null), [ctx, id]);
  return !!ctx;
}
