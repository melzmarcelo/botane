"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Campo, Carregando, Cartao, Etiqueta } from "@/components/ui";
import { plural } from "@/lib/numeros";
import ExplicaTela from "@/components/explica-tela";
import BotaoExportar from "@/components/exportar";

type Permissao = { chave: string; modulo: string; descricao: string; ordem: number };
type Papel = {
  id: number;
  nome: string;
  descricao: string | null;
  sistema: boolean;
  tela_simples: boolean;
  permissoes: string[];
  usuarios: number;
};

export default function PaginaPapeis() {
  const aviso = useAviso();
  const [papeis, setPapeis] = useState<Papel[] | null>(null);
  const [permissoes, setPermissoes] = useState<Permissao[]>([]);
  const [sel, setSel] = useState<Papel | null>(null);
  const [novoNome, setNovoNome] = useState("");
  const [marcadas, setMarcadas] = useState<Set<string>>(new Set());
  const [simples, setSimples] = useState(false);
  const [erro, setErro] = useState("");

  async function carregar() {
    try {
      const [p, x] = await Promise.all([
        api.get<Papel[]>("/papeis"),
        api.get<Permissao[]>("/permissoes"),
      ]);
      setPapeis(p);
      setPermissoes(x);
      setSel((atual) => (atual ? (p.find((i) => i.id === atual.id) ?? p[0]) : p[0]) ?? null);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }

  useEffect(() => {
    void carregar();
  }, []);

  useEffect(() => {
    setMarcadas(new Set(sel?.permissoes ?? []));
    setSimples(!!sel?.tela_simples);
  }, [sel]);

  const porModulo = useMemo(() => {
    const m = new Map<string, Permissao[]>();
    for (const p of permissoes) {
      if (!m.has(p.modulo)) m.set(p.modulo, []);
      m.get(p.modulo)!.push(p);
    }
    return [...m.entries()];
  }, [permissoes]);

  function alternar(chave: string) {
    const n = new Set(marcadas);
    if (n.has(chave)) n.delete(chave);
    else n.add(chave);
    setMarcadas(n);
  }

  async function salvar() {
    if (!sel) return;
    setErro("");
    try {
      await api.put(`/papeis/${sel.id}`, { permissoes: [...marcadas], tela_simples: simples });
      aviso.sucesso("Papel salvo.");
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível salvar");
    }
  }

  async function criar(e: FormEvent) {
    e.preventDefault();
    setErro("");
    try {
      await api.post("/papeis", { nome: novoNome, permissoes: [] });
      setNovoNome("");
      await carregar();
    } catch (err) {
      aviso.erro(err instanceof Error ? err.message : "Não foi possível criar");
    }
  }

  async function copiar(p: Papel) {
    setErro("");
    try {
      await api.post("/papeis", {
        nome: `${p.nome} (cópia)`,
        descricao: p.descricao,
        permissoes: p.permissoes,
        tela_simples: p.tela_simples,
      });
      await carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível copiar");
    }
  }

  if (erro && !papeis) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!papeis) return <Carregando />;

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="rotulo">Administração</p>
          <h1 className="mt-1 text-[30px] font-bold tracking-tight">Papéis e permissões</h1>
          <ExplicaTela>
            Os papéis de fábrica vêm prontos e não são editáveis — copie um e ajuste a cópia.
            Ver custo é permissão à parte de ver a ficha.
          </ExplicaTela>
        </div>
        {/* 🔑 O mesmo relatório da tela de Usuários, aberto na visão por papel. */}
        <BotaoExportar relatorio="acessos" rotulo="Permissões por papel"
                       iniciais={{ detalhe_acessos: "papeis" }} />
      </header>

      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      <div className="grid gap-6 lg:grid-cols-[300px_minmax(0,1fr)]">
        <div className="flex flex-col gap-4">
          <Cartao titulo="Papéis">
            {/* ⚠️ A lista ROLA dentro do cartão (auditoria de 29/10/2026): com 124 papéis na
                base de teste a tela passava de 8 mil pixels, e o papel aberto ficava lá no topo. */}
            <ul className="flex max-h-[60vh] flex-col gap-1 overflow-y-auto overscroll-contain" id="papeis-lista">
              {papeis.map((p) => (
                <li key={p.id}>
                  <button
                    onClick={() => setSel(p)}
                    className={`w-full rounded px-3 py-2 text-left ${
                      sel?.id === p.id ? "bg-erva-claro" : "hover:bg-superficie2"
                    }`}
                  >
                    <span className="flex items-center gap-2">
                      <span className="font-semibold">{p.nome}</span>
                      {p.sistema && <Etiqueta>fábrica</Etiqueta>}
                      {p.tela_simples && <Etiqueta cor="erva">tela simples</Etiqueta>}
                    </span>
                    <span className="mono mt-0.5 block text-[11.5px] text-suave">
                      {plural(p.permissoes.length, "permissão", "permissões")} · {plural(p.usuarios, "usuário", "usuários")}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </Cartao>

          <Cartao titulo="Novo papel">
            <form onSubmit={criar} className="flex flex-col gap-3">
              <Campo rotulo="Nome">
                <input
                  className="campo"
                  required
                  minLength={2}
                  value={novoNome}
                  onChange={(e) => setNovoNome(e.target.value)}
                />
              </Campo>
              <button className="btn btn-secundario" type="submit">
                Criar vazio
              </button>
            </form>
          </Cartao>
        </div>

        {sel && (
          <Cartao
            titulo={sel.nome}
            descricao={sel.descricao ?? undefined}
            acao={
              sel.sistema ? (
                <button className="btn btn-secundario" onClick={() => void copiar(sel)}>
                  Copiar e ajustar
                </button>
              ) : (
                <button className="btn btn-primario" onClick={salvar}>
                  Salvar
                </button>
              )
            }
          >
            {sel.sistema && (
              <div className="mb-4">
                <Aviso tipo="info">
                  Papel de fábrica: a lista abaixo é só leitura. Ele é redefinido a cada
                  atualização do sistema — por isso a customização vive numa cópia.
                </Aviso>
              </div>
            )}

            {!sel.sistema && (
              <label className="mb-5 flex items-start gap-3 rounded-lg bg-superficie2 p-4" htmlFor="papel-tela-simples">
                <input id="papel-tela-simples" type="checkbox" className="mt-1 h-5 w-5 accent-erva"
                       checked={simples} onChange={(e) => setSimples(e.target.checked)} />
                <span>
                  <b>Usar a tela simples</b>
                  <span className="block text-[13.5px] text-suave">
                    Para a equipe do dia a dia: só botões grandes com as tarefas da pessoa. Vale
                    quando <b>todos</b> os papéis dela têm esta marca, e não muda nenhuma
                    permissão.{" "}
                    <Link href="/tarefas" className="text-erva underline underline-offset-2">
                      Ver a tela com as suas tarefas
                    </Link>
                  </span>
                </span>
              </label>
            )}

            <div className="grid gap-5 sm:grid-cols-2">
              {porModulo.map(([modulo, lista]) => (
                <div key={modulo}>
                  <p className="rotulo border-b border-linha pb-1.5">{modulo}</p>
                  <ul className="mt-2 flex flex-col gap-1.5">
                    {lista.map((p) => (
                      <li key={p.chave} className="flex items-start gap-2">
                        <input
                          id={p.chave}
                          type="checkbox"
                          className="mt-1 h-4 w-4 accent-erva"
                          disabled={sel.sistema}
                          checked={marcadas.has(p.chave)}
                          onChange={() => alternar(p.chave)}
                        />
                        <label htmlFor={p.chave} className="cursor-pointer">
                          <span className="text-[14px]">{p.descricao}</span>
                          <span className="mono block text-[11px] text-suave">{p.chave}</span>
                        </label>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </Cartao>
        )}
      </div>
    </div>
  );
}
