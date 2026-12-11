/**
 * Anexos das contas a pagar e a receber (11/12/2026, migração 205) — camada de service.
 * Vários arquivos por lançamento, já na criação e depois. Foto (reduzida aqui) ou PDF.
 */
import { api } from "@/lib/api";
import { reduzirFoto } from "@/lib/imagem";

export type OrigemAnexo = "pagar" | "receber";
export type Anexo = {
  id: number; nome_original: string | null; tipo: string; bytes: number; descricao: string | null;
  criado_em: string; criado_por_nome: string | null;
};

export const listarAnexos = (origem: OrigemAnexo, id: number) =>
  api.get<Anexo[]>(`/financeiro-anexos/${origem}/${id}`);

export async function enviarAnexo(origem: OrigemAnexo, id: number, arquivo: File, descricao?: string) {
  const enviar = arquivo.type === "application/pdf" ? arquivo : await reduzirFoto(arquivo);
  const fd = new FormData();
  // O nome original vai junto, para a lista dizer o que é (a foto reduzida perde o nome).
  fd.append("arquivo", enviar, arquivo.name);
  if (descricao?.trim()) fd.append("descricao", descricao.trim());
  return api.upload<{ id: number; message: string }>(`/financeiro-anexos/${origem}/${id}`, fd);
}

/** Envia vários arquivos para vários registros (as parcelas de uma compra levam os mesmos). Devolve as falhas. */
export async function enviarAnexos(origem: OrigemAnexo, ids: number[], arquivos: File[]): Promise<string[]> {
  const falhas: string[] = [];
  for (const id of ids) {
    for (const a of arquivos) {
      try { await enviarAnexo(origem, id, a); }
      catch (e) { falhas.push(`${a.name}: ${e instanceof Error ? e.message : e}`); }
    }
  }
  return [...new Set(falhas)];
}

export const abrirAnexo = (id: number) => api.imagem(`/financeiro-anexos/arquivo/${id}`);
export const excluirAnexo = (id: number) => api.delete<{ message: string }>(`/financeiro-anexos/${id}`);
