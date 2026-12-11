/**
 * Compartilhar um arquivo pelo CELULAR sem levar link junto (11/12/2026, relatado pelo dono).
 *
 * 🔑 O problema: o PDF baixado no celular, compartilhado com o WhatsApp a partir dos downloads do Chrome,
 * chegava com uma segunda mensagem "blob:https://sistema…/1f1b…" — o endereço interno de onde o navegador
 * tirou o arquivo. Quem recebe clica e não abre nada, e parece um link suspeito. O nome do arquivo estava certo.
 * A saída é a folha de compartilhar do próprio aparelho (`navigator.share` com `files`): ela entrega SÓ o
 * arquivo, com o nome, e o WhatsApp aparece lá. No computador (sem a folha), continua o download.
 *
 * ⚠️ A folha exige um toque RECENTE: depois de esperar o servidor montar o PDF, o navegador pode recusar
 * (NotAllowedError). Aí aparece um botão "Compartilhar PDF" no rodapé da tela — o toque nele é novo e vale.
 */

/** Celular ou tablet com a folha de compartilhar que aceita arquivo. */
export function podeCompartilharArquivo(arquivo: File): boolean {
  if (typeof navigator === "undefined" || typeof window === "undefined") return false;
  if (!navigator.share || !navigator.canShare) return false;
  // Só no toque: no computador a folha do Windows/Mac é estranha para quem quer o arquivo na pasta.
  if (!window.matchMedia?.("(pointer: coarse)").matches) return false;
  try {
    return navigator.canShare({ files: [arquivo] });
  } catch {
    return false;
  }
}

/** Abre a folha. "ok" | "cancelado" (a pessoa fechou) | "sem_toque" (o navegador pediu um toque novo). */
async function abrirFolha(arquivo: File): Promise<"ok" | "cancelado" | "sem_toque" | "falhou"> {
  try {
    await navigator.share({ files: [arquivo], title: arquivo.name });
    return "ok";
  } catch (e) {
    const nome = (e as { name?: string })?.name;
    if (nome === "AbortError") return "cancelado";
    if (nome === "NotAllowedError") return "sem_toque";
    return "falhou";
  }
}

/** O botão de reserva, para quando a folha pediu um toque novo. Some ao usar, ao fechar ou em 60 s. */
function oferecerBotao(arquivo: File, salvar: () => void): void {
  document.getElementById("botane-compartilhar")?.remove();
  const caixa = document.createElement("div");
  caixa.id = "botane-compartilhar";
  caixa.setAttribute("role", "dialog");
  caixa.style.cssText =
    "position:fixed;left:12px;right:12px;bottom:16px;z-index:2147483647;background:#fff;border-radius:14px;" +
    "box-shadow:0 8px 30px rgba(0,0,0,.25);padding:14px;font:14px/1.35 system-ui,sans-serif;color:#222;";
  const texto = document.createElement("p");
  texto.style.cssText = "margin:0 0 10px;word-break:break-all;";
  texto.textContent = `${arquivo.name} pronto.`;
  const linha = document.createElement("div");
  linha.style.cssText = "display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap;";
  const botao = (rotulo: string, primario: boolean, acao: () => void) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = rotulo;
    b.style.cssText =
      "border:0;border-radius:10px;padding:10px 14px;font:inherit;font-weight:600;cursor:pointer;" +
      (primario ? "background:#2f5d3a;color:#fff;" : "background:#eee;color:#222;");
    b.onclick = acao;
    linha.appendChild(b);
    return b;
  };
  const fechar = () => caixa.remove();
  botao("Fechar", false, fechar);
  botao("Salvar no aparelho", false, () => {
    fechar();
    salvar();
  });
  botao("Compartilhar PDF", true, () => {
    fechar();
    void abrirFolha(arquivo);
  }).dataset.compartilhar = "1";
  caixa.append(texto, linha);
  document.body.appendChild(caixa);
  setTimeout(fechar, 60000);
}

/**
 * Entrega o arquivo: no celular, pela folha de compartilhar (só o arquivo, sem link);
 * no computador, ou se a folha não existir, pelo download de sempre (`salvar`).
 */
export async function entregarArquivo(arquivo: File, salvar: () => void): Promise<void> {
  if (!podeCompartilharArquivo(arquivo)) {
    salvar();
    return;
  }
  const r = await abrirFolha(arquivo);
  // Fechou a folha sem escolher: talvez quisesse só guardar — o botão oferece as duas coisas.
  if (r === "sem_toque" || r === "cancelado") oferecerBotao(arquivo, salvar);
  else if (r === "falhou") salvar();
}
