"use client";

/**
 * Portal de Clientes → Vales → Cadastro: os modelos de vale da loja.
 *
 * 🔑 **Pedido do dono (01/12/2026):** nome, período de vigência e a arte que será impressa, com as
 * informações (valor, código, validade, nome e quem recebe) no lugar que a casa escolher.
 * ⚠️ É o MODELO. Os vales emitidos, com código e saldo, são as próximas partes.
 */

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import CabecalhoTela from "@/components/cabecalho-tela";
import { Paginacao, fatiar, usePaginacao } from "@/components/paginacao";
import { Aviso, Campo, Carregando, Etiqueta, Modal, Vazio } from "@/components/ui";
import { urlArquivo } from "@/lib/api";
import { plural, reais } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import * as vales from "@/lib/vales";

/** Hoje no fuso de quem usa: `toISOString` viraria amanhã depois das 21h. */
const hoje = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

function NovoVale({ aoFechar }: { aoFechar: () => void }) {
  const router = useRouter();
  const [nome, setNome] = useState("");
  const [de, setDe] = useState(hoje);
  const [ate, setAte] = useState("");
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  async function criar(e: FormEvent) {
    e.preventDefault();
    setErro("");
    setOcupado(true);
    try {
      const v = await vales.criar({
        nome, vigencia_de: de, vigencia_ate: ate || null, ativo: true,
        largura_mm: vales.LARGURA_PADRAO_MM, campos: [],
        valores: [], validade_meses: vales.VALIDADE_PADRAO_MESES, no_site: false,
        codigo_mascara: vales.MASCARA_PADRAO,
        desconto_tipo: null, desconto: null,
      });
      router.push(`/vales/${v.id}`);
    } catch (x) {
      setErro(x instanceof Error ? x.message : "Não foi possível criar o vale.");
      setOcupado(false);
    }
  }

  return (
    <Modal titulo="Novo vale" descricao="Depois de criar, você envia a imagem e posiciona as informações."
           aoFechar={aoFechar} largura="520px">
      <form onSubmit={criar} className="flex flex-col gap-4">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        <Campo rotulo="Nome">
          <input className="campo" id="vale-nome" value={nome} onChange={(e) => setNome(e.target.value)}
                 placeholder="Vale-presente de Natal" required minLength={2} maxLength={120} autoFocus />
        </Campo>
        <div className="grid gap-4 sm:grid-cols-2">
          <Campo rotulo="Vigência: de">
            <input className="campo" id="vale-de" type="date" value={de} onChange={(e) => setDe(e.target.value)} required />
          </Campo>
          <Campo rotulo="Até" opcional dica="Em branco, fica sem prazo.">
            <input className="campo" id="vale-ate" type="date" min={de} value={ate} onChange={(e) => setAte(e.target.value)} />
          </Campo>
        </div>
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className="btn btn-secundario" onClick={aoFechar}>Cancelar</button>
          <button className="btn btn-primario" id="criar-vale" disabled={ocupado}>
            {ocupado ? "Criando…" : "Criar e montar a arte"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export default function PaginaVales() {
  const { pode } = useSessao();
  const [lista, setLista] = useState<vales.ValeModelo[] | null>(null);
  const [erro, setErro] = useState("");
  const [criando, setCriando] = useState(false);
  const pag = usePaginacao("vales", { filtros: [] });
  const { setTotal } = pag;

  const carregar = useCallback(async () => {
    try {
      const l = await vales.listar();
      setLista(l);
      setTotal(l.length);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Falha ao carregar");
    }
  }, [setTotal]);
  useEffect(() => { void carregar(); }, [carregar]);

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoTela
        caminho="Portal de Clientes · Vales"
        titulo={<>Cadastro de vales</>}
        explica={<>Os modelos de vale: o nome, a vigência e a arte impressa, com as informações no lugar que você escolher.</>}
        acoes={pode("vales.editar") ? (
          <button type="button" className="btn btn-primario" id="novo-vale" onClick={() => setCriando(true)}>Novo vale</button>
        ) : undefined}
      />
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!lista ? (!erro && <Carregando />) : !lista.length ? (
        <Vazio>Nenhum vale cadastrado ainda. Crie o primeiro e monte a arte dele.</Vazio>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3" aria-label="vales desta loja">
          {fatiar(lista, pag).map((v) => (
            <li key={v.id} className="cartao flex flex-col gap-3 p-5" data-vale={v.id}>
              <div className="flex aspect-[3/2] items-center justify-center overflow-hidden rounded-md border border-linha bg-superficie2">
                {v.imagem_url ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={`${urlArquivo(v.imagem_url)}?w=480`} alt="" loading="lazy" className="h-full w-full object-contain" />
                ) : (
                  <span className="text-[13.5px] text-alerta">⚠ falta a imagem</span>
                )}
              </div>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <Link href={`/vales/${v.id}`} className="link-registro text-[17px] font-bold tracking-tight">{v.nome}</Link>
                <Etiqueta cor={v.situacao === "VIGENTE" ? "erva" : v.situacao === "INATIVO" ? "neutro" : "alerta"}>
                  {vales.ROTULO_SITUACAO[v.situacao]}
                </Etiqueta>
              </div>
              <p className="text-[13.5px] text-suave">
                {vales.vigenciaEmPalavras(v)} · {v.campos.length
                  ? plural(v.campos.length, "informação na arte", "informações na arte") : "nenhuma informação na arte"}
              </p>
              <p className="text-[13.5px] text-suave">
                {v.valores.length ? v.valores.map((x) => reais(x)).join(" · ") : <span className="text-alerta">⚠ faltam os valores</span>}
              </p>
              <Link href={`/vales/${v.id}`} className="btn btn-secundario mt-auto self-end">Abrir</Link>
            </li>
          ))}
        </ul>
      )}
      {!!lista?.length && <Paginacao p={pag} rotulo="vales" />}
      {criando && <NovoVale aoFechar={() => setCriando(false)} />}
    </div>
  );
}
