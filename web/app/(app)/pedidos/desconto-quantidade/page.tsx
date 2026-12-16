"use client";

import { useEffect, useMemo, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import CabecalhoTela from "@/components/cabecalho-tela";
import { Aviso, Campo, Carregando, Cartao } from "@/components/ui";
import { textoParaNumero } from "@/lib/numeros";
import { regraDesconto, salvarRegraDesconto, type RegraDesconto } from "@/lib/orcamentos";
import { useSessao } from "@/lib/sessao";
import { pedirCategorias, type Opcao } from "@/lib/vendas-painel";

/**
 * Pedidos ▸ Desconto por quantidade (221). 🔑 A regra da casa (15/12/2026): produto pedido acima de 50 unidades tem
 * 10% de desconto na quantidade INTEIRA (melhoria #3, 16/12/2026 — antes só nas que passavam de 50); entregas e bebidas não entram. Aqui a loja muda o limite, o
 * percentual e as categorias que ficam de fora. Cada orçamento e pedido digitado ainda pode tirar o desconto no seu.
 */
export default function DescontoPorQuantidade() {
  const aviso = useAviso();
  const { pode, unidade } = useSessao();
  const podeEditar = pode("pedidos.regras");
  const [r, setR] = useState<RegraDesconto | null>(null);
  const [limite, setLimite] = useState("");
  const [pct, setPct] = useState("");
  const [cats, setCats] = useState<Opcao[]>([]);
  const [erro, setErro] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => {
    setErro(null);
    Promise.all([regraDesconto(), pedirCategorias()])
      .then(([regra, c]) => {
        setR(regra); setCats(c);
        setLimite(String(regra.a_partir_de).replace(".", ","));
        setPct(String(regra.percentual).replace(".", ","));
      })
      .catch((e) => setErro(e instanceof Error ? e.message : "Não foi possível carregar"));
  }, [unidade]);

  const ordenadas = useMemo(
    () => [...cats].sort((a, b) => (a.caminho ?? a.nome).localeCompare(b.caminho ?? b.nome, "pt-BR")), [cats]);

  async function salvar() {
    if (!r) return;
    const a = textoParaNumero(limite);
    const p = textoParaNumero(pct);
    if (a == null || a < 0) return aviso.erro("Informe a partir de quantas unidades.");
    if (!p || p <= 0 || p > 100) return aviso.erro("O percentual vai de 0,01 a 100.");
    setOcupado(true);
    try {
      const novo = await salvarRegraDesconto({ ...r, a_partir_de: a, percentual: p });
      setR(novo);
      aviso.sucesso("Regra salva. Vale para os próximos orçamentos e pedidos digitados.");
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível salvar");
    } finally {
      setOcupado(false);
    }
  }

  const marcar = (id: number, sim: boolean) => r && setR({
    ...r, categorias_excluidas: sim ? [...r.categorias_excluidas, id] : r.categorias_excluidas.filter((x) => x !== id),
  });

  return (
    <div className="flex flex-col gap-5">
      <CabecalhoTela caminho="Pedidos" titulo="Desconto por quantidade"
                     explica={<>Nos orçamentos e pedidos digitados: o produto pedido acima do limite ganha o desconto
                       na quantidade inteira (limite de 50: 51 unidades → desconto nas 51). Entrega e
                       montagem nunca entram, e as categorias marcadas abaixo também não. Cada orçamento pode tirar o
                       desconto no seu. Orçamento já salvo não muda.</>}
                     acoes={podeEditar && r ? (
                       <button type="button" className="btn btn-primario" id="regra-salvar" disabled={ocupado}
                               aria-busy={ocupado} onClick={salvar}>Salvar</button>) : null} />
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      {!r && !erro && <Carregando />}
      {r && (
        <>
          <Cartao>
            <label className="flex items-center gap-2.5 text-[15px] font-semibold">
              <input type="checkbox" className="h-5 w-5" id="regra-ativo" checked={r.ativo} disabled={!podeEditar}
                     onChange={(e) => setR({ ...r, ativo: e.target.checked })} />
              Usar o desconto por quantidade nesta loja
            </label>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 sm:max-w-md">
              <Campo rotulo="Acima de (unidades do mesmo produto)">
                <input className="campo num" id="regra-limite" inputMode="decimal" value={limite} disabled={!podeEditar}
                       onChange={(e) => setLimite(e.target.value)} />
              </Campo>
              <Campo rotulo="Desconto (%)">
                <input className="campo num" id="regra-percentual" inputMode="decimal" value={pct} disabled={!podeEditar}
                       onChange={(e) => setPct(e.target.value)} />
              </Campo>
            </div>
          </Cartao>
          <Cartao>
            <h2 className="text-[16px] font-semibold">Ficam de fora</h2>
            <p className="mt-1 text-[13.5px] text-suave">
              Produtos destas categorias (e das filhas delas) não ganham o desconto: as bebidas e os serviços, como
              as entregas cadastradas como produto. Item livre, sem cadastro, entra.
            </p>
            <ul className="mt-3 grid gap-1 sm:grid-cols-2" id="regra-categorias">
              {ordenadas.map((c) => (
                <li key={c.id}>
                  <label className="flex min-h-[40px] cursor-pointer items-center gap-2.5 text-[14px]">
                    <input type="checkbox" className="h-5 w-5" checked={r.categorias_excluidas.includes(c.id)} disabled={!podeEditar}
                           data-categoria={c.id} onChange={(e) => marcar(c.id, e.target.checked)} />
                    <span>{c.caminho ?? c.nome}</span>
                  </label>
                </li>
              ))}
            </ul>
          </Cartao>
        </>
      )}
    </div>
  );
}
