"use client";

/**
 * Vales → Emissão → "Cadastrar vale antigo" (177): o vale vendido ANTES do sistema, com o código que o
 * cliente já tem na mão.
 *
 * 🔑 Pedido do dono (02/12/2026): "opção para cadastrar os códigos já gerados anteriormente". Nasce pago; o que
 * já foi gasto vira uma baixa "antes do sistema", e o saldo fecha. Depois disso o caixa usa como qualquer vale.
 * "Gravar e cadastrar outro" deixa a janela aberta (com modelo e datas) para passar uma lista inteira.
 */

import { useEffect, useState, type FormEvent } from "react";

import { Aviso, Campo, CampoMoeda, Carregando, Modal } from "@/components/ui";
import { moedaParaNumero, reais } from "@/lib/numeros";
import * as emissao from "@/lib/vales-emissao";

const frase = (e: unknown) => (e instanceof Error ? e.message : "Não foi possível concluir.");
const hoje = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);

/** "2026-01-31" + 1 mês → "2026-02-28" (o último dia, quando o mês é mais curto; a regra da API). */
function somarMeses(iso: string, meses: number): string {
  const [a, m, d] = iso.split("-").map(Number);
  const alvo = new Date(Date.UTC(a, m - 1 + meses, 1));
  const ultimo = new Date(Date.UTC(alvo.getUTCFullYear(), alvo.getUTCMonth() + 1, 0)).getUTCDate();
  alvo.setUTCDate(Math.min(d, ultimo));
  return alvo.toISOString().slice(0, 10);
}

export default function CadastrarValeAntigo({ aoFechar, aoGravar }: {
  aoFechar: () => void; aoGravar: (v: emissao.Vale, outro: boolean) => void;
}) {
  const [modelos, setModelos] = useState<Awaited<ReturnType<typeof emissao.modelosParaAntigos>> | null>(null);
  const [idModelo, setIdModelo] = useState(0);
  const [codigo, setCodigo] = useState("");
  const [valor, setValor] = useState("");
  const [pago, setPago] = useState("");
  const [usado, setUsado] = useState("");
  const [vendidoEm, setVendidoEm] = useState("");
  const [validade, setValidade] = useState("");
  const [validadeTocada, setValidadeTocada] = useState(false);
  const [presenteia, setPresenteia] = useState("");
  const [recebe, setRecebe] = useState("");
  const [telefone, setTelefone] = useState("");
  const [observacao, setObservacao] = useState("");
  const [chave, setChave] = useState(emissao.novaChave);
  const [erro, setErro] = useState("");
  const [ultimo, setUltimo] = useState("");
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => {
    emissao.modelosParaAntigos()
      .then((l) => { setModelos(l); if (l.length === 1) setIdModelo(l[0].id); })
      .catch((e) => setErro(frase(e)));
  }, []);
  const modelo = modelos?.find((m) => m.id === idModelo) ?? null;

  // O vencimento sugerido: a data da venda + os meses do modelo (até a pessoa mexer nele).
  useEffect(() => {
    if (!validadeTocada && vendidoEm && modelo) setValidade(somarMeses(vendidoEm, modelo.validade_meses));
  }, [vendidoEm, modelo, validadeTocada]);

  const nValor = moedaParaNumero(valor) ?? 0;
  const nPago = pago.trim() ? moedaParaNumero(pago) : null;
  const nUsado = usado.trim() ? moedaParaNumero(usado) : null;
  const letras = codigo.replace(/[^0-9A-Z]/g, "").length;
  const problema = !idModelo ? "Escolha o modelo."
    : letras < 4 ? "Digite o código (ao menos 4 letras ou números)."
      : !nValor ? "Informe o valor do vale."
        : nPago !== null && nPago > nValor ? "O valor pago não pode ser maior que o valor do vale."
          : nUsado !== null && nUsado > nValor ? "O já usado não pode ser maior que o valor do vale."
            : !vendidoEm ? "Informe quando foi vendido."
              : vendidoEm > hoje() ? "A data da venda não pode ser no futuro."
                : !validade ? "Informe até quando vale."
                  : validade < vendidoEm ? "O vencimento não pode ser antes da venda." : "";

  async function gravar(e: FormEvent, outro: boolean) {
    e.preventDefault();
    if (problema) return setErro(problema);
    setErro("");
    setOcupado(true);
    try {
      const v = await emissao.cadastrarAntigo({
        id_modelo: idModelo, codigo, valor: nValor, valor_pago: nPago, usado: nUsado,
        vendido_em: vendidoEm, validade, presenteia: presenteia.trim() || null, recebe: recebe.trim() || null,
        telefone: telefone.trim() || null, observacao: observacao.trim() || null, chave,
      });
      aoGravar(v, outro);
      if (outro) {
        // Fica o modelo e as datas (uma lista costuma ser da mesma época); o resto limpa.
        setUltimo(`Gravado: ${reais(v.valor)}, código terminado em ${v.codigo_final}${v.saldo !== v.valor ? `, saldo ${reais(v.saldo)}` : ""}.`);
        setCodigo(""); setValor(""); setPago(""); setUsado(""); setPresenteia(""); setRecebe("");
        setTelefone(""); setObservacao(""); setChave(emissao.novaChave());
        document.getElementById("antigo-codigo")?.focus();
      }
    } catch (x) {
      setErro(frase(x));
    } finally {
      setOcupado(false);
    }
  }

  return (
    <Modal titulo="Cadastrar vale antigo" aoFechar={aoFechar} largura="640px"
           descricao="O vale vendido antes do sistema, com o código que o cliente já tem. Entra pago; o caixa usa como qualquer outro.">
      <form onSubmit={(e) => void gravar(e, false)} className="flex flex-col gap-4" id="form-vale-antigo">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        {ultimo && <Aviso tipo="ok">{ultimo}</Aviso>}
        {!modelos ? (!erro && <Carregando />) : !modelos.length ? (
          <Aviso tipo="info">Cadastre um modelo de vale antes (Vales ▸ Cadastro).</Aviso>
        ) : (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <Campo rotulo="Modelo">
                <select className="campo" id="antigo-modelo" value={idModelo || ""} required
                        onChange={(e) => setIdModelo(Number(e.target.value))}>
                  <option value="">Escolha…</option>
                  {modelos.map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
                </select>
              </Campo>
              <Campo rotulo="Código" dica="Como está no vale do cliente. Traço e espaço não contam.">
                <input className="campo mono uppercase" id="antigo-codigo" value={codigo} maxLength={40}
                       autoComplete="off" spellCheck={false}
                       onChange={(e) => setCodigo(e.target.value.toUpperCase())} />
              </Campo>
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <span className="rotulo-campo">Valor do vale</span>
                <div className="mt-1.5" id="antigo-valor"><CampoMoeda valor={valor} aoMudar={setValor} /></div>
              </div>
              <div>
                <span className="rotulo-campo">Valor pago <span className="font-normal text-suave">(opcional)</span></span>
                <div className="mt-1.5" id="antigo-pago"><CampoMoeda valor={pago} aoMudar={setPago} /></div>
                <span className="dica-campo">Em branco, o valor do vale.</span>
              </div>
              <div>
                <span className="rotulo-campo">Já usado <span className="font-normal text-suave">(opcional)</span></span>
                <div className="mt-1.5" id="antigo-usado"><CampoMoeda valor={usado} aoMudar={setUsado} /></div>
                <span className="dica-campo">
                  {nValor && nUsado ? <>Fica com saldo de <b>{reais(Math.max(nValor - nUsado, 0))}</b>.</> : "Se já gastou uma parte."}
                </span>
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <Campo rotulo="Vendido em">
                <input className="campo" type="date" id="antigo-vendido" value={vendidoEm} max={hoje()}
                       onChange={(e) => setVendidoEm(e.target.value)} />
              </Campo>
              <Campo rotulo="Usar até" dica={modelo ? `Sugerido: a venda + ${modelo.validade_meses} meses (o do modelo). Pode mudar.` : undefined}>
                <input className="campo" type="date" id="antigo-validade" value={validade} min={vendidoEm || undefined}
                       onChange={(e) => { setValidade(e.target.value); setValidadeTocada(true); }} />
              </Campo>
            </div>
            {validade && validade < hoje() && (
              <Aviso tipo="info">Este vale já está vencido. Ele entra assim; quem pode ajustar o vencimento faz isso na tela Usar vale.</Aviso>
            )}
            <div className="grid gap-3 sm:grid-cols-2">
              <Campo rotulo="Quem presenteia" opcional>
                <input className="campo" id="antigo-presenteia" value={presenteia} maxLength={80} autoComplete="off"
                       onChange={(e) => setPresenteia(e.target.value)} />
              </Campo>
              <Campo rotulo="Quem irá receber" opcional>
                <input className="campo" id="antigo-recebe" value={recebe} maxLength={80} autoComplete="off"
                       onChange={(e) => setRecebe(e.target.value)} />
              </Campo>
              <Campo rotulo="WhatsApp do cliente" opcional>
                <input className="campo" id="antigo-telefone" value={telefone} maxLength={20} inputMode="tel"
                       autoComplete="off" placeholder="(47) 99999-9999" onChange={(e) => setTelefone(e.target.value)} />
              </Campo>
              <Campo rotulo="Observação" opcional>
                <input className="campo" id="antigo-observacao" value={observacao} maxLength={300} autoComplete="off"
                       placeholder="ex.: da planilha de 2025" onChange={(e) => setObservacao(e.target.value)} />
              </Campo>
            </div>
          </>
        )}
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className="btn btn-secundario" onClick={aoFechar}>Voltar</button>
          <button type="button" className="btn btn-secundario" id="antigo-gravar-outro" disabled={ocupado || !modelos?.length}
                  onClick={(e) => void gravar(e as unknown as FormEvent, true)}>
            Gravar e cadastrar outro
          </button>
          <button className="btn btn-primario" id="antigo-gravar" disabled={ocupado || !modelos?.length}>
            {ocupado ? "Gravando…" : "Gravar"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
