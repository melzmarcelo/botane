"use client";

import AtalhosDeData from "@/components/atalhos-de-data";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import ExplicaTela from "@/components/explica-tela";
import {
  BotaoColunas, CabecalhoOrdenavel, type ColunaGrade, DensidadeGrade, useGrade, VisoesDaGrade,
} from "@/components/grade-configuravel";
import { Paginacao, usePaginacao } from "@/components/paginacao";
import { Aviso, Carregando, Cartao, Etiqueta, Vazio } from "@/components/ui";
import { useEstadoNaUrl } from "@/lib/estado-na-url";
import { listarClientes, type Cliente, type FiltrosClientes } from "@/lib/reservas";
import { useSessao } from "@/lib/sessao";

import { plural } from "@/lib/numeros";
/**
 * Os clientes cadastrados pelo site — o grid do Portal de Clientes.
 *
 * 🔑 **Pedido do dono (24/09/2026):** *"dentro do Portal do Cliente, vamos criar o
 * menu e a página para listar os clientes cadastrados. Em grid paginado padrão do
 * sistema."* Paginação do SERVIDOR (`usePaginacao` + `X-Total`), busca na URL.
 * 🔑 **07/12/2026 (pedido do dono):** *"colocar ordenações, para vermos quem são os últimos cadastrados, filtros. E
 * podemos até ligar as métricas ao usuário"*. Ordem pelos cabeçalhos (abre nos cadastros MAIS RECENTES), filtros na
 * URL, a coluna "Último acesso" ao app e o nome levando à ficha do cliente (com o histórico de acessos).
 *
 * ⚠️ **A rede inteira**, não a loja do seletor: desde a migração 087 o cadastro é
 * único por telefone. A coluna "Cadastro" diz em que loja ele nasceu.
 */

const GENERO: Record<string, string> = {
  FEMININO: "Feminino",
  MASCULINO: "Masculino",
  OUTRO: "Outro",
  NAO_INFORMADO: "Não informado",
};

/** "99999999999" → "(99) 99999-9999". O que não tiver 10 ou 11 dígitos sai como veio. */
function telefone(t: string) {
  const m = t.match(/^(\d{2})(\d{4,5})(\d{4})$/);
  return m ? `(${m[1]}) ${m[2]}-${m[3]}` : t;
}

/** AAAA-MM-DD (ou ISO com hora) → DD/MM/AAAA. */
const data = (iso: string | null) => (iso ? iso.slice(0, 10).split("-").reverse().join("/") : "—");

/** "há 3 dias", "hoje", "ontem" — o último acesso lido de relance. */
function haQuanto(iso: string | null) {
  if (!iso) return null;
  const dias = Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000);
  if (dias <= 0) return "hoje";
  if (dias === 1) return "ontem";
  if (dias < 30) return `há ${dias} dias`;
  const meses = Math.floor(dias / 30);
  return meses < 12 ? `há ${plural(meses, "mês", "meses")}` : `há ${plural(Math.floor(meses / 12), "ano", "anos")}`;
}

/** A coluna → a ordem que o servidor entende. Coluna fora daqui não ordena. */
const ORDEM_DA_COLUNA: Record<string, string> = {
  nome: "nome", cadastro: "cadastro", ultima: "ultima", reservas: "reservas", acesso: "acesso",
  fidelidade: "fidelidade", nascimento: "aniversario",
};

/** 🔑 As colunas do grid (layout novo — grid configurável, 05/11/2026). O nome não sai. */
const COLUNAS: (ColunaGrade & { th: string; td: (c: Cliente) => React.ReactNode })[] = [
  { chave: "nome", rotulo: "Nome", fixa: true, th: "min-w-[200px]", td: (c) => (
    <Link href={`/reservas/clientes/${c.id}`} className="link-registro font-medium">{c.nome}</Link>
  ) },
  { chave: "telefone", rotulo: "Telefone", th: "w-[140px]", td: (c) => <span className="mono whitespace-nowrap">{telefone(c.telefone)}</span> },
  { chave: "cidade", rotulo: "Cidade", th: "min-w-[120px]", td: (c) => c.cidade || "—" },
  { chave: "origem", rotulo: "Origem", th: "w-[120px]", td: (c) => (
    <>
      {/* Sem origem e sem importação = cadastro feito no nosso site. */}
      {c.origem || (c.importado_de ? "—" : "Site")}
      {c.importado_de && <span className="block text-[12px] text-suave">do LeadsFood</span>}
    </>
  ) },
  { chave: "etiquetas", rotulo: "Etiquetas", th: "min-w-[180px]", td: (c) => c.etiquetas?.length ? (
    <span className="flex flex-wrap gap-1">{c.etiquetas.map((e) => <Etiqueta key={e}>{e}</Etiqueta>)}</span>
  ) : <span className="text-suave">—</span> },
  { chave: "genero", rotulo: "Gênero", th: "w-[120px]", td: (c) => (c.genero ? GENERO[c.genero] ?? c.genero : "—") },
  { chave: "nascimento", rotulo: "Nascimento", th: "num w-[110px]", td: (c) => <span className="mono">{data(c.nascimento)}</span> },
  { chave: "reservas", rotulo: "Reservas", th: "num w-[90px]", td: (c) => (
    <span className="mono">
      {c.reservas}
      {/* Cancelada e não-comparecimento à parte: somar os dois faria o cliente que nunca vem
          parecer o mais fiel. */}
      {c.canceladas > 0 && <span className="block text-[11.5px] text-suave">+{c.canceladas} canc.</span>}
    </span>
  ) },
  { chave: "ultima", rotulo: "Última", th: "num w-[110px]", td: (c) => <span className="mono">{data(c.ultima)}</span> },
  { chave: "acesso", rotulo: "Último acesso", th: "w-[130px]", td: (c) => (c.ultimo_acesso ? (
    <span title={new Date(c.ultimo_acesso).toLocaleString("pt-BR")}>
      {haQuanto(c.ultimo_acesso)}
      <span className="block text-[12px] text-suave">{plural(c.acessos, "visita", "visitas")} ao app</span>
    </span>
  ) : <span className="text-suave">—</span>) },
  { chave: "fidelidade", rotulo: "Fidelidade", th: "w-[110px]", td: (c) => (c.no_cartao || c.premios ? (
    <span className="text-[13px]">
      <span className="mono">{c.no_cartao}</span> visita(s)
      {c.premios > 0 && <span className="block text-[12px] text-suave">{plural(c.premios, "prêmio", "prêmios")}</span>}
    </span>
  ) : <span className="text-suave">—</span>) },
  { chave: "cadastro", rotulo: "Cadastro", th: "w-[140px]", td: (c) => (
    <>
      <span className="mono">{data(c.criado_em)}</span>
      {c.loja && <span className="block text-[12px] text-suave">{c.loja}</span>}
    </>
  ) },
  { chave: "termo", rotulo: "Termo", th: "w-[120px]", td: (c) => (
    // ⚠️ Cadastro de antes de 24/09/2026 não viu termo nenhum: "sem registro" é o fato.
    c.termo_aceito_em ? (
      <span title={`Versão ${c.termo_versao ?? "?"}`}>
        <Etiqueta cor="erva">aceito</Etiqueta>
        <span className="mono block text-[11.5px] text-suave">{data(c.termo_aceito_em)}</span>
      </span>
    ) : <span className="text-[12.5px] text-suave">sem registro</span>
  ) },
];
const PELA_CHAVE = new Map(COLUNAS.map((c) => [c.chave, c]));

export default function ClientesDoPortal() {
  const { pode, eu } = useSessao();
  const [busca, setBusca] = useEstadoNaUrl<string>("busca", "");
  // 🔑 Abre nos cadastros mais recentes: "quem são os últimos cadastrados" foi o pedido.
  const [ordem, setOrdem] = useEstadoNaUrl<string>("ordem", "cadastro", { atraso: 0 });
  const [direcao, setDirecao] = useEstadoNaUrl<string>("direcao", "desc", { atraso: 0 });
  const [origem, setOrigem] = useEstadoNaUrl<string>("origem", "", { atraso: 0 });
  const [loja, setLoja] = useEstadoNaUrl<string>("loja", "", { atraso: 0 });
  const [cadastroDe, setCadastroDe] = useEstadoNaUrl<string>("cadastro_de", "", { atraso: 0 });
  const [cadastroAte, setCadastroAte] = useEstadoNaUrl<string>("cadastro_ate", "", { atraso: 0 });
  const [reservas, setReservas] = useEstadoNaUrl<string>("reservas", "", { atraso: 0 });
  const [acesso, setAcesso] = useEstadoNaUrl<string>("acesso", "", { atraso: 0 });
  const [aniversario, setAniversario] = useEstadoNaUrl<string>("aniversario", "", { atraso: 0 });
  const [fidelidade, setFidelidade] = useEstadoNaUrl<string>("fidelidade", "", { atraso: 0 });
  const [termo, setTermo] = useEstadoNaUrl<string>("termo", "", { atraso: 0 });
  const [lista, setLista] = useState<Cliente[] | null>(null);
  const [erro, setErro] = useState("");
  const filtros: FiltrosClientes = {
    ordem, direcao, origem, loja, cadastro_de: cadastroDe, cadastro_ate: cadastroAte, reservas, acesso,
    aniversario, fidelidade, termo,
  };
  const chaveFiltros = JSON.stringify(filtros);
  const pag = usePaginacao("clientes-portal", { filtros: [busca, chaveFiltros] });
  const g = useGrade("clientes-portal", COLUNAS);
  const lojas = eu?.unidades ?? [];
  const algumFiltro = !!(origem || loja || cadastroDe || cadastroAte || reservas || acesso || aniversario
    || fidelidade || termo);

  const carregar = useCallback(async () => {
    // ⚠️ Espera a preferência de "por página": buscar antes dispara duas buscas
    // e a atrasada sobrescreve a certa (ver `usePaginacao`).
    if (!pag.pronto) return;
    try {
      const r = await listarClientes(pag.parametros, busca, JSON.parse(chaveFiltros));
      setLista(r.itens);
      pag.setTotal(r.total);
      setErro("");
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar os clientes");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pag.pronto, busca, chaveFiltros, pag.offset, pag.porPagina]);

  useEffect(() => {
    const t = setTimeout(() => void carregar(), busca ? 300 : 0);
    return () => clearTimeout(t);
  }, [carregar, busca]);

  const ordenar = (coluna: string) => {
    const k = ORDEM_DA_COLUNA[coluna];
    if (!k) return;
    if (ordem === k) setDirecao(direcao === "asc" ? "desc" : "asc");
    else {
      setOrdem(k);
      // Datas e números abrem do maior (o mais recente, o que mais reservou); nome e aniversário, do começo.
      setDirecao(k === "nome" || k === "aniversario" ? "asc" : "desc");
    }
  };
  const limpar = () => {
    setOrigem(""); setLoja(""); setCadastroDe(""); setCadastroAte(""); setReservas(""); setAcesso("");
    setAniversario(""); setFidelidade(""); setTermo("");
  };
  const seletor = (id: string, rotulo: string, valor: string, mudar: (v: string) => void,
                   opcoes: [string, string][]) => (
    <label className="block" key={id}>
      <span className="rotulo-campo">{rotulo}</span>
      <select id={id} className="campo mt-1.5" value={valor} onChange={(e) => mudar(e.target.value)}>
        {opcoes.map(([v, r]) => <option key={v} value={v}>{r}</option>)}
      </select>
    </label>
  );

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="rotulo">Portal de Clientes</p>
          <h1 className="mt-1 text-[26px] font-bold tracking-tight sm:text-[30px]">Clientes</h1>
          <ExplicaTela>
            Quem se cadastrou pelo site para reservar ou abrir um cardápio, e quem veio do
            LeadsFood. O cadastro vale para todas as lojas: o telefone é único. Toque no nome para
            ver a ficha, com as reservas, os pedidos e os acessos ao app.
          </ExplicaTela>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href="/reservas/clientes/painel" className="btn btn-secundario" id="ir-painel-clientes">
            Painel de clientes
          </Link>
          {/* 🔑 A importação do LeadsFood (30/10/2026) — só para quem configura as reservas. */}
          {pode("reservas.configurar") && (
            <Link href="/reservas/clientes/importar" className="btn btn-secundario" id="ir-importar-leadsfood">
              Importar do LeadsFood
            </Link>
          )}
        </div>
      </header>

      {erro && <Aviso tipo="erro">{erro}</Aviso>}

      <VisoesDaGrade g={g} />

      <Cartao>
        <div className="grid gap-4">
          <label className="block">
            <span className="rotulo-campo">Buscar</span>
            <input
              className="campo mt-1.5"
              placeholder="nome ou telefone"
              value={busca}
              onChange={(e) => setBusca(e.target.value)}
            />
          </label>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" id="filtros-clientes">
            {seletor("filtro-origem", "Origem", origem, setOrigem,
              [["", "Todas"], ["site", "Cadastro pelo site"], ["leadsfood", "Do LeadsFood"]])}
            {lojas.length > 1 && seletor("filtro-loja", "Loja do cadastro", loja, setLoja,
              [["", "Todas"], ...lojas.map((u) => [String(u.id), u.apelido || u.nome] as [string, string])])}
            {seletor("filtro-acesso", "Acesso ao app", acesso, setAcesso,
              [["", "Qualquer"], ["7", "Nos últimos 7 dias"], ["30", "Nos últimos 30 dias"],
               ["90", "Nos últimos 90 dias"], ["nunca", "Sem acesso registrado"]])}
            {seletor("filtro-reservas", "Reservas", reservas, setReservas,
              [["", "Qualquer"], ["com", "Já reservou"], ["sem", "Nunca reservou"]])}
            {seletor("filtro-aniversario", "Aniversário", aniversario, setAniversario,
              [["", "Qualquer"], ["mes", "Faz aniversário este mês"]])}
            {seletor("filtro-fidelidade", "Fidelidade", fidelidade, setFidelidade,
              [["", "Qualquer"], ["com", "Tem visita no cartão"]])}
            {seletor("filtro-termo", "Termo", termo, setTermo,
              [["", "Qualquer"], ["aceito", "Aceito"], ["sem", "Sem registro"]])}
            <AtalhosDeData prefixo="cadastro-data" idDe="filtro-cadastro-de" de={cadastroDe} ate={cadastroAte}
                           aoMudar={(d, a) => { setCadastroDe(d); setCadastroAte(a); }} />
            <div className="grid grid-cols-2 gap-2">
              <label className="block">
                <span className="rotulo-campo">Cadastro de</span>
                <input type="date" id="filtro-cadastro-de" className="campo mt-1.5" value={cadastroDe}
                       onChange={(e) => setCadastroDe(e.target.value)} />
              </label>
              <label className="block">
                <span className="rotulo-campo">até</span>
                <input type="date" id="filtro-cadastro-ate" className="campo mt-1.5" value={cadastroAte}
                       onChange={(e) => setCadastroAte(e.target.value)} />
              </label>
            </div>
          </div>
          {algumFiltro && (
            <div>
              <button type="button" className="link-acao" id="limpar-filtros-clientes" onClick={limpar}>
                Limpar filtros
              </button>
            </div>
          )}
        </div>
      </Cartao>

      <Cartao titulo={lista ? `${pag.total ?? lista.length} cliente(s)` : "Clientes"}>
        {!lista ? (
          <Carregando />
        ) : !lista.length ? (
          <Vazio>{busca || algumFiltro ? "Nenhum cliente com essa busca ou filtro." : "Nenhum cliente cadastrado ainda."}</Vazio>
        ) : (
          <>
            <div className="mb-3 hidden items-center justify-end gap-2 md:flex">
              <DensidadeGrade g={g} />
              <BotaoColunas g={g} />
            </div>
            <div className="grid-rolante">
              <table className={`tabela ${g.compacta ? "tabela-compacta" : ""}`}>
                <thead>
                  <tr>
                    {g.visiveis.map((c) => {
                      const def = PELA_CHAVE.get(c.chave);
                      const k = ORDEM_DA_COLUNA[c.chave];
                      return k ? (
                        <CabecalhoOrdenavel key={c.chave} rotulo={c.rotulo} num={def?.th.startsWith("num")}
                                            ativo={ordem === k} direcao={direcao === "asc" ? "asc" : "desc"}
                                            aoOrdenar={() => ordenar(c.chave)} />
                      ) : <th key={c.chave} className={def?.th}>{c.rotulo}</th>;
                    })}
                  </tr>
                </thead>
                <tbody>
                  {lista.map((cl) => (
                    <tr key={cl.id}>
                      {g.visiveis.map((c) => {
                        const def = PELA_CHAVE.get(c.chave);
                        return <td key={c.chave} className={def?.th.startsWith("num") ? "num" : undefined}>{def?.td(cl)}</td>;
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
        <Paginacao p={pag} rotulo="clientes" />
      </Cartao>
    </div>
  );
}
