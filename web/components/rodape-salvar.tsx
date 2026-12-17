"use client";

import type { ReactNode } from "react";

/**
 * 🔑 1.5.09 (17/12/2026, dono: "o botão salvar no topo, mas no fim da página também — ou um rodapé fixo com o
 * salvar. Para todo o sistema. E só um salvar por página; tendo mais de um, separar por aba").
 *
 * O rodapé FIXO de salvar: fica preso no pé da tela enquanto se rola, então o Salvar está sempre à mão — no fim da
 * página e no meio dela. O botão do topo continua no cabeçalho (`BotaoSalvar`), e os dois fazem a MESMA coisa.
 *
 * ⚠️ Dentro de um `<form>`, sem `aoSalvar`, o botão é `type="submit"` — o Enter num campo continua salvando.
 * ⚠️ Uma tela tem UM rodapé destes. Duas partes com gravações separadas viram ABAS, cada uma com o seu.
 * ⚠️ Fica acima da barra da versão (32px) e, no celular, acima da barra de navegação: ver `.rodape-salvar` no CSS.
 */
export function RodapeSalvar({
  salvando = false,
  aoSalvar,
  rotulo = "Salvar",
  desabilitado = false,
  alterado,
  recado,
  children,
  form,
  id = "rodape-salvar",
  idBotao,
}: {
  salvando?: boolean;
  /** Sem ele, o botão envia o `<form>` em volta. */
  aoSalvar?: () => void;
  rotulo?: string;
  desabilitado?: boolean;
  /** Quando a tela sabe dizer: `true` mostra "Alterações não salvas"; `false`, "Tudo salvo". */
  alterado?: boolean;
  /** Um recado à esquerda, no lugar do estado (ex.: "Você tem acesso de leitura"). */
  recado?: ReactNode;
  /** Outros botões, à esquerda do Salvar (ex.: Cancelar). */
  children?: ReactNode;
  /** O id do `<form>`, quando o rodapé fica FORA dele. */
  form?: string;
  id?: string;
  /** O id do botão, quando um teste ou um atalho já o procurava por ele. */
  idBotao?: string;
}) {
  return (
    <div className="rodape-salvar nao-imprimir" id={id} role="region" aria-label="Salvar">
      <span className="rodape-salvar-estado" aria-live="polite">
        {recado ?? (alterado === undefined ? null : alterado
          ? <><span className="rodape-salvar-ponto" aria-hidden /> Alterações não salvas</>
          : "Tudo salvo")}
      </span>
      <div className="flex items-center gap-2">
        {children}
        <BotaoSalvar salvando={salvando} aoSalvar={aoSalvar} rotulo={rotulo} desabilitado={desabilitado} form={form}
                     id={idBotao ?? `${id}-botao`} />
      </div>
    </div>
  );
}

/** O Salvar do TOPO — o mesmo do rodapé. */
export function BotaoSalvar({
  salvando = false,
  aoSalvar,
  rotulo = "Salvar",
  desabilitado = false,
  form,
  id,
}: {
  salvando?: boolean;
  aoSalvar?: () => void;
  rotulo?: string;
  desabilitado?: boolean;
  /** O id do `<form>`, quando o botão fica FORA dele (o do topo, no cabeçalho). */
  form?: string;
  id?: string;
}) {
  return (
    <button className="btn btn-primario" id={id} form={aoSalvar ? undefined : form} type={aoSalvar ? "button" : "submit"}
            onClick={aoSalvar} aria-busy={salvando} disabled={salvando || desabilitado}>
      {salvando ? "Salvando…" : rotulo}
    </button>
  );
}
