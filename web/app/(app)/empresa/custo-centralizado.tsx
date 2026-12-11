"use client";

import { useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Carregando, Cartao, Confirmacao } from "@/components/ui";
import {
  gravarCustoCentral, lojasAtivas, obterCustoCentral, previaCustoCentral,
  type CustoCentral, type PreviaCustoCentral,
} from "@/lib/custo-central";
import { custo, plural, qtd, reais } from "@/lib/numeros";

/**
 * Administração → Empresa → Custo centralizado (migração 208, 11/12/2026, pedido do dono): "gostaria de uma
 * configuração na empresa para utilizar Custo centralizado em determinada loja, sendo assim, todo o sistema passa a
 * considerar o custo correto daquela loja". Alcance escolhido: tudo, até o estoque.
 * 🔑 Escolher a loja mostra a PRÉVIA (o que muda no estoque das outras lojas) antes de aplicar; aplicar alinha por
 * AJUSTE_CUSTO no razão de cada loja. Desligar não reescreve nada.
 */
export default function CustoCentralizado() {
  const aviso = useAviso();
  const [atual, setAtual] = useState<CustoCentral | null>(null);
  const [lojas, setLojas] = useState<{ id: number; nome: string }[]>([]);
  const [escolha, setEscolha] = useState<string>("");
  const [previa, setPrevia] = useState<PreviaCustoCentral | null>(null);
  const [carregandoPrevia, setCarregandoPrevia] = useState(false);
  const [confirmando, setConfirmando] = useState(false);
  const [gravando, setGravando] = useState(false);
  const [erro, setErro] = useState("");

  useEffect(() => {
    Promise.all([obterCustoCentral(), lojasAtivas()])
      .then(([c, l]) => { setAtual(c); setLojas(l); setEscolha(c.id_unidade ? String(c.id_unidade) : ""); })
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar"));
  }, []);

  const idEscolhido = escolha ? Number(escolha) : null;
  const mudou = !!atual && idEscolhido !== atual.id_unidade;

  useEffect(() => {
    setPrevia(null);
    if (!mudou || idEscolhido === null) return;
    let vivo = true;
    setCarregandoPrevia(true);
    previaCustoCentral(idEscolhido)
      .then((p) => { if (vivo) setPrevia(p); })
      .catch((e) => aviso.erro(e instanceof Error ? e.message : "Não foi possível montar a prévia"))
      .finally(() => { if (vivo) setCarregandoPrevia(false); });
    return () => { vivo = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [escolha, atual?.id_unidade]);

  async function aplicar() {
    setGravando(true);
    try {
      const r = await gravarCustoCentral(idEscolhido);
      setAtual({ id_unidade: r.id_unidade, loja: r.loja });
      setConfirmando(false);
      aviso.sucesso(r.message);
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível gravar");
    } finally {
      setGravando(false);
    }
  }

  if (erro) return <Aviso tipo="erro">{erro}</Aviso>;
  if (!atual) return <Carregando />;
  const nomeEscolhido = lojas.find((l) => l.id === idEscolhido)?.nome;

  return (
    <Cartao titulo="Custo centralizado"
            descricao="Quando as compras e a produção acontecem numa loja só, as outras passam a usar o custo dela em tudo: ficha técnica, custo do prato vendido, precificação, margem e o valor do estoque.">
      <div className="flex flex-col gap-4" id="custo-central">
        <p className="text-[14px]" id="custo-central-situacao">
          {atual.id_unidade
            ? <>Hoje o custo de todas as lojas é o da loja <b>{atual.loja}</b>.</>
            : <>Hoje cada loja tem o seu próprio custo médio.</>}
        </p>
        <label className="flex flex-wrap items-center gap-2 text-[14px]">
          Usar o custo de
          <select className="campo py-1.5" style={{ width: "auto", minWidth: "16rem" }} id="custo-central-loja"
                  value={escolha} onChange={(e) => setEscolha(e.target.value)}>
            <option value="">Nenhuma — cada loja com o seu custo</option>
            {lojas.map((l) => <option key={l.id} value={l.id}>{l.nome}</option>)}
          </select>
        </label>

        {mudou && idEscolhido !== null && (
          carregandoPrevia || !previa ? <Carregando /> : (
            <div className="flex flex-col gap-3" id="custo-central-previa">
              {previa.produtos === 0 ? (
                <Aviso tipo="info">As outras lojas já estão no custo da loja {nomeEscolhido}: nada a reavaliar.</Aviso>
              ) : (
                <Aviso tipo="info">
                  Ao aplicar, {plural(previa.produtos, "produto passa", "produtos passam")} a ter nas outras lojas o
                  custo da loja {nomeEscolhido}.{" "}
                  {previa.reavaliadas > 0 && <>
                    {plural(previa.reavaliadas, "prateleira com saldo é reavaliada", "prateleiras com saldo são reavaliadas")}
                    {" "}(efeito no valor do estoque: <b>{reais(previa.diferenca)}</b>, lançado como ajuste de custo —
                    no CMV entra com o sinal trocado).{" "}
                  </>}
                  {previa.so_custo > 0 && <>{plural(previa.so_custo, "outra só recebe", "outras só recebem")} o custo (sem saldo).</>}
                </Aviso>
              )}
              {previa.lojas.length > 0 && (
                <div className="grid-rolante">
                  <table className="tabela">
                    <thead><tr><th>Loja</th><th className="num">Produtos</th><th className="num">Reavaliadas</th>
                      <th className="num">Efeito no estoque</th></tr></thead>
                    <tbody>
                      {previa.lojas.map((l) => (
                        <tr key={l.id_unidade} data-custo-central-loja={l.id_unidade}>
                          <td>{l.loja}</td><td className="num mono">{l.produtos}</td>
                          <td className="num mono">{l.reavaliadas}</td>
                          <td className="num mono">{reais(l.diferenca)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {previa.exemplos.length > 0 && (
                <details>
                  <summary className="cursor-pointer text-[13.5px]">As maiores diferenças ({previa.exemplos.length})</summary>
                  <div className="grid-rolante mt-2">
                    <table className="tabela">
                      <thead><tr><th>Loja</th><th>Produto</th><th className="num">Saldo</th>
                        <th className="num">Custo hoje</th><th className="num">Custo central</th>
                        <th className="num">Diferença</th></tr></thead>
                      <tbody>
                        {previa.exemplos.map((x, i) => (
                          <tr key={i}>
                            <td>{x.loja}</td><td>{x.produto}</td><td className="num mono">{qtd(x.quantidade)}</td>
                            <td className="num mono">{custo(x.custo_atual)}</td>
                            <td className="num mono">{custo(x.custo_central)}</td>
                            <td className="num mono">{reais(x.diferenca)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </details>
              )}
            </div>
          )
        )}

        {mudou && idEscolhido === null && (
          <Aviso tipo="info">
            Desligando, cada loja volta a calcular o próprio custo médio a partir do custo que cada produto tem hoje.
            Nada é reavaliado.
          </Aviso>
        )}

        <p className="text-[12.5px] text-suave">
          Com o custo centralizado, ajuste de custo e reprocessamento são feitos na loja central; as outras acompanham
          sozinhas. Nota lançada direto numa outra loja entra no estoque pelo custo da central (o valor da nota segue no
          financeiro).
        </p>

        {mudou && (
          <div className="flex justify-end">
            <button className="btn btn-primario" id="custo-central-aplicar" disabled={carregandoPrevia}
                    onClick={() => setConfirmando(true)}>
              {idEscolhido === null ? "Desligar o custo centralizado" : "Aplicar"}
            </button>
          </div>
        )}
      </div>
      {confirmando && (
        <Confirmacao titulo={idEscolhido === null ? "Desligar o custo centralizado?" : `Centralizar o custo na loja ${nomeEscolhido}?`}
                     rotuloConfirmar={idEscolhido === null ? "Desligar" : "Aplicar"} ocupado={gravando}
                     aoConfirmar={() => void aplicar()} aoCancelar={() => setConfirmando(false)}>
          {idEscolhido === null
            ? "Cada loja volta a ter o próprio custo médio."
            : previa && previa.reavaliadas > 0
              ? `O estoque das outras lojas será reavaliado (${reais(previa.diferenca)}), com lançamento de ajuste de custo no razão de cada uma. O lançamento não se apaga: para voltar atrás, desligue (o custo fica como está).`
              : "As outras lojas passam a usar este custo daqui para a frente."}
        </Confirmacao>
      )}
    </Cartao>
  );
}
