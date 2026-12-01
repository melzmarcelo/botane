/** Sem acento e em minúsculas, para comparar texto digitado. */
export const semAcento = (s: string) =>
  s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

/**
 * O texto casa com o que foi digitado? Sem acento, com as palavras em qualquer ordem.
 *
 * 🔑 A mesma regra da busca do servidor (`busca_norm` e `busca_padroes`, migração 169): o
 * corretor do celular põe o acento sozinho, e "pão" não achava "PAO". Vale para as listas que
 * já estão na tela, sem ida ao servidor.
 */
export function casaBusca(alvo: string, termo: string): boolean {
  const texto = semAcento(alvo);
  return semAcento(termo).trim().split(/\s+/).every((palavra) => texto.includes(palavra));
}
