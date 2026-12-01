import { useCallback, useEffect, useRef, useState } from "react";

import { ErroApi } from "@/lib/api";
import { chaveDoItem, type Gravacao, gravarItem, type ItemDaContagem } from "@/lib/contagem";
import { envioIncerto } from "@/lib/tarefas";

/**
 * A fila da contagem no aparelho (172).
 *
 * 🔑 **O número vai para o aparelho ANTES de ir para o servidor.** Câmara fria não tem sinal:
 * o que foi contado lá espera e sai sozinho quando a internet volta, mesmo que a página tenha
 * sido recarregada.
 * 🔑 Reenviar não duplica: gravar o mesmo número no mesmo item dá no mesmo lugar.
 * ⚠️ O que o servidor RECUSA não é tentado de novo para sempre: vira pergunta (outra pessoa
 * contou) ou problema (unidade que não converte, contagem encerrada), e a pessoa decide.
 * ⚠️ Um problema não segura o resto da fila.
 */
export type NaFila = {
  nome: string;
  envio: Gravacao;
  /** Muda a cada nova digitação: é o que diz se a resposta que chegou ainda vale. */
  versao: number;
  /** Outra pessoa já contou: espera a decisão. */
  conflito?: string;
  /** O servidor recusou. */
  problema?: string;
};
type Fila = Record<string, NaFila>;

const ESPERA = 5000;

export function useFilaDaContagem(idContagem: string, idUsuario: number,
                                  aoGravar: (itens: ItemDaContagem[], contados: number, total: number) => void) {
  const nome = `botane.contagem.${idContagem}.${idUsuario}`;
  const fila = useRef<Fila | null>(null);
  if (fila.current === null) {
    try {
      fila.current = (JSON.parse(localStorage.getItem(nome) ?? "{}") as Fila) ?? {};
    } catch {
      fila.current = {};
    }
  }
  const [estado, setEstado] = useState<Fila>(fila.current);
  const [semRede, setSemRede] = useState(false);
  /** O aparelho não guarda (armazenamento cheio ou bloqueado): a pessoa precisa saber. */
  const [semGuardar, setSemGuardar] = useState(false);
  const enviando = useRef(false);
  const vivo = useRef(true);
  const avisar = useRef(aoGravar);
  avisar.current = aoGravar;

  const salvar = useCallback((nova: Fila) => {
    fila.current = nova;
    try {
      if (Object.keys(nova).length) localStorage.setItem(nome, JSON.stringify(nova));
      else localStorage.removeItem(nome);
      if (vivo.current) setSemGuardar(false);
    } catch {
      if (vivo.current) setSemGuardar(true);
    }
    if (vivo.current) setEstado(nova);
  }, [nome]);

  const esvaziar = useCallback(async () => {
    if (enviando.current) return;
    enviando.current = true;
    try {
      for (;;) {
        // ⚠️ Relê a cada volta: a pessoa continua contando enquanto a fila anda.
        const proximo = Object.entries(fila.current ?? {}).find(([, x]) => !x.conflito && !x.problema);
        if (!proximo || !vivo.current) break;
        const [chave, item] = proximo;
        // Digitaram outro número durante o envio? O que chegou é do anterior: não mexe no novo.
        const aindaVale = () => fila.current?.[chave]?.versao === item.versao;
        try {
          const r = await gravarItem(idContagem, item.envio);
          if (vivo.current) setSemRede(false);
          if (aindaVale()) {
            const { [chave]: _pronto, ...resto } = fila.current!;
            salvar(resto);
          }
          if (vivo.current) avisar.current(r.itens, r.contados, r.total_itens);
        } catch (e) {
          // Sessão vencida não é recusa do item: ele fica na fila para depois de entrar de novo.
          if (envioIncerto(e) || (e instanceof ErroApi && e.status === 401)) {
            if (vivo.current) setSemRede(true);
            break;
          }
          if (aindaVale()) {
            const texto = e instanceof Error ? e.message : "Não foi possível gravar";
            salvar({ ...fila.current!, [chave]: { ...item,
              ...(e instanceof ErroApi && e.status === 409 ? { conflito: texto } : { problema: texto }) } });
          }
        }
      }
    } finally {
      enviando.current = false;
    }
  }, [idContagem, salvar]);

  useEffect(() => {
    vivo.current = true;
    void esvaziar();
    const t = setInterval(() => void esvaziar(), ESPERA);
    const voltou = () => void esvaziar();
    window.addEventListener("online", voltou);
    return () => {
      vivo.current = false;
      clearInterval(t);
      window.removeEventListener("online", voltou);
    };
  }, [esvaziar]);

  const por = useCallback((nomeDoItem: string, envio: Gravacao) => {
    const chave = chaveDoItem(envio);
    salvar({ ...fila.current!, [chave]: { nome: nomeDoItem, envio, versao: Date.now() + Math.random() } });
    void esvaziar();
  }, [esvaziar, salvar]);

  /** Fica com o número do servidor: tira o da fila. */
  const descartar = useCallback((chave: string) => {
    const { [chave]: _fora, ...resto } = fila.current!;
    salvar(resto);
  }, [salvar]);

  /** Fica com o MEU: reenvia sem perguntar de novo. */
  const usarOMeu = useCallback((chave: string) => {
    const item = fila.current?.[chave];
    if (!item) return;
    salvar({ ...fila.current!, [chave]: { nome: item.nome, envio: { ...item.envio, conferir: false },
                                          versao: Date.now() + Math.random() } });
    void esvaziar();
  }, [esvaziar, salvar]);

  return { fila: estado, semRede, semGuardar, por, descartar, usarOMeu };
}
