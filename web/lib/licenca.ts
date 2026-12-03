/**
 * Liberação de telas da instalação (migração 180) — só o programador.
 * ⚠️ As listas são do que está DESLIGADO: tela nova de um deploy nasce ligada.
 */
import { api } from "./api";

export type SituacaoLiberacao = {
  telas_desligadas: string[];
  chaves_desligadas: string[];
  permissoes: { chave: string; modulo: string; descricao: string | null }[];
};

export const obterLiberacao = () => api.get<SituacaoLiberacao>("/licenca");

export const gravarLiberacao = (telas_desligadas: string[], chaves_desligadas: string[]) =>
  api.put<{ message: string; telas_desligadas: string[]; chaves_desligadas: string[] }>(
    "/licenca", { telas_desligadas, chaves_desligadas });
