"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { Aviso, Carregando, Etiqueta } from "@/components/ui";
import FormularioUsuario, { Vinculo, arranjoMisto, lojasDosVinculos } from "../formulario";
import Voltar from "@/components/voltar";
import ChavesDeAcesso from "@/components/chaves-de-acesso";
import { chavesDoUsuario } from "@/lib/tokens-api";

type Usuario = {
  id: number;
  nome: string;
  email: string;
  login: string;
  telefone: string | null;
  ativo: boolean;
  bloqueado: boolean;
  ultimo_acesso: string | null;
  papeis: Vinculo[];
  /** ⚠️ Vazio quer dizer TODOS — a mesma convenção da loja. */
  setores: { id: number; nome: string }[];
  id_pessoa: number | null;
  pessoa: string | null;
};

/** Corrigir um usuário — a mesma forma da criação, para o olho reconhecer. */
export default function PaginaUsuario() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [u, setU] = useState<Usuario | null>(null);
  const [erro, setErro] = useState("");

  const carregar = useCallback(async () => {
    try {
      // ⚠️ (08/12/2026) Era a LISTA (`limite=500`) e o `find` pelo id — escrito quando não havia
      // `GET /usuarios/{id}`. Com mais de 500 usuários (4.195 na base de testes) o usuário caía fora da
      // página e a tela dizia "não encontrado". Agora pede o usuário direto; o 404 vira a mesma mensagem.
      setU(await api.get<Usuario>(`/usuarios/${id}`));
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, [id]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  // ⚠️ Usuário inativo não recebe chave: sem `criar`, o cartão não oferece.
  // Ver e revogar continuam — quem reativar precisa matar o que ficou.
  const fonte = useMemo(() => {
    if (!u) return null;
    const f = chavesDoUsuario(u.id);
    return u.ativo ? f : { ...f, criar: undefined };
  }, [u]);

  if (erro) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!u || !fonte) return <Carregando />;

  return (
    <div className="flex flex-col gap-6">
      <header>
        <Voltar href="/usuarios">
          usuários
        </Voltar>
        <h1 className="mt-1 break-words text-[24px] font-bold tracking-tight sm:text-[30px]">
          {u.nome}
        </h1>
        <p className="mt-1 text-suave">usuário <strong className="text-tinta">{u.login}</strong>{u.login !== u.email && <> · {u.email}</>}</p>
        <div className="mt-1.5 flex flex-wrap items-center gap-2">
          {!u.ativo && <Etiqueta cor="alerta">inativo</Etiqueta>}
          {u.bloqueado && <Etiqueta cor="alerta">bloqueado</Etiqueta>}
          <span className="text-[12.5px] text-suave">
            último acesso:{" "}
            {u.ultimo_acesso ? new Date(u.ultimo_acesso).toLocaleString("pt-BR") : "nunca"}
          </span>
        </div>
      </header>

      <FormularioUsuario
        inicial={{
          nome: u.nome,
          login: u.login ?? u.email,
          email: u.email,
          telefone: u.telefone ?? "",
          senha: "",
          // ⚠️ Repetido, porque o mesmo papel aparece uma vez por loja.
          papeis: [...new Set(u.papeis.map((v) => v.id_papel))],
          unidades: lojasDosVinculos(u.papeis),
          // ⚠️ **Vazio vira NULO aqui**, e não uma lista vazia: no formulário,
          // nulo é "a casa toda" e lista vazia é "só estes, e ainda não escolhi
          // nenhum" — um estado que a tela recusa salvar. Ler vazio como vazio
          // abriria o cadastro de todo mundo já em erro.
          setores: u.setores?.length ? u.setores.map((st) => st.id) : null,
          id_pessoa: u.id_pessoa ?? null,
          pessoa_rotulo: u.pessoa ?? null,
          pessoa_nova: null,
        }}
        misto={arranjoMisto(u.papeis)}
        id={u.id}
        aoGravar={() => router.push("/usuarios")}
      />

      <ChavesDeAcesso
        fonte={fonte}
        descricao="Para o Claude consultar o sistema em nome desta pessoa, com as mesmas permissões e lojas dela. Só leitura: com a chave não se altera nada."
      />
    </div>
  );
}
