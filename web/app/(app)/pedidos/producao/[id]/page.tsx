"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Campo, Carregando, Cartao, Etiqueta, Modal } from "@/components/ui";
import Voltar from "@/components/voltar";
import { dataCurta } from "@/lib/datas";
import {
  alterarOs, imprimirOs, marcarOs, obterOs, porSetor, qtd, type LinhaOs, type OrdemServico,
} from "@/lib/ordens-servico";
import { fone, quando } from "@/lib/pedidos";
import { useSessao } from "@/lib/sessao";

/**
 * Uma ordem de serviço: o checklist por setor (218, etapa 3 do estudo de pedidos, 14/12/2026).
 *
 * 🔑 Como o modelo impresso do dono (OS_Denis): blocos por setor com caixa de marcar, a separação e embalagem no
 * fim, o pagamento como SITUAÇÃO (sem valores — decisão 11). Tudo marcado = pronta; o pedido passa a aguardar a
 * entrega. Imprimir sai a folha inteira ou só a parte de um setor.
 */
export default function OrdemDeServico() {
  const { id } = useParams<{ id: string }>();
  const aviso = useAviso();
  const { pode, unidade } = useSessao();
  const [o, setO] = useState<OrdemServico | null>(null);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [editando, setEditando] = useState(false);

  const carregar = useCallback(() => {
    obterOs(Number(id)).then((x) => { setO(x); setErro(""); })
      .catch((e) => setErro(e instanceof Error ? e.message : "Ordem de serviço não encontrada"));
  }, [id]);
  useEffect(() => carregar(), [carregar]);

  if (erro) return <div className="flex flex-col gap-4"><Voltar href="/pedidos/producao">Produção</Voltar><Aviso tipo="erro">{erro}</Aviso></div>;
  if (!o) return <Carregando />;
  const podeMarcar = pode("pedidos.producao") && o.id_unidade === unidade && o.situacao !== "CANCELADA";
  const separacao = o.itens.find((i) => i.tipo === "SEPARACAO");
  const imprimir = (idSetor?: number | null) =>
    void imprimirOs(o.id, idSetor).catch((e) => aviso.erro(e instanceof Error ? e.message : "Falha ao imprimir"));

  async function marcar(ids: number[], feito: boolean) {
    setOcupado(true);
    try {
      const r = await marcarOs(ids, feito);
      aviso.sucesso(r.message);
      carregar();
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível marcar");
    } finally {
      setOcupado(false);
    }
  }

  const Linha = ({ i }: { i: LinhaOs }) => (
    // 🔑 Etapa 2 do celular: a LINHA inteira marca (`label` + `linha-marcavel`), com 56–64 px — na cozinha, de luva
    // e com pressa, mirar num quadrado de 24 px não dá.
    <li className="py-1" data-linha-os={i.id}>
     <label className="linha-marcavel">
      <input type="checkbox" aria-label={`marcar ${i.nome}`} checked={!!i.feito_em}
             disabled={!podeMarcar || ocupado} onChange={() => void marcar([i.id], !i.feito_em)} />
      {i.tipo === "ITEM" && <span className="mono w-14 text-right text-[20px] font-bold">{qtd(i.quantidade)}</span>}
      <div className="min-w-0 flex-1">
        <p className={`text-[16px] ${i.feito_em ? "text-suave line-through" : ""}`}>{i.nome}</p>
        {i.observacao && <p className="text-[12.5px] text-suave">obs.: {i.observacao}</p>}
        {i.feito_em && <p className="text-[12px] text-suave">feito {quando(i.feito_em)}{i.feito_por_nome ? ` · ${i.feito_por_nome}` : ""}</p>}
      </div>
     </label>
    </li>
  );

  return (
    <div className="flex flex-col gap-5">
      <Voltar href="/pedidos/producao">Produção</Voltar>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="rotulo"><Link className="link-acao" href={`/pedidos/${o.id_pedido}`}>pedido {o.numero}</Link> · {o.loja}</p>
          <h1 className="titulo mt-1">Ordem de serviço {o.numero}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-2" id="os-situacao-detalhe">
            <Etiqueta cor={o.situacao === "PRONTA" ? "erva" : o.situacao === "ABERTA" ? "alerta" : "neutro"}>
              {o.situacao_rotulo.toLowerCase()}</Etiqueta>
            <span className="text-[13.5px] text-suave">{o.feitas} de {o.linhas} marcada(s)</span>
          </div>
        </div>
        <div className="acoes-tela flex flex-wrap gap-2">
          {podeMarcar && <button className="btn btn-secundario" id="os-alterar" onClick={() => setEditando(true)}>Dia e observação</button>}
          <button className="btn btn-primario nao-desce" id="os-imprimir" onClick={() => imprimir()}>Imprimir</button>
        </div>
      </div>
      {o.situacao === "CANCELADA" && <Aviso tipo="info">O pedido foi cancelado: esta OS não vai mais à produção.</Aviso>}
      {!podeMarcar && o.situacao !== "CANCELADA" && o.id_unidade !== unidade && (
        <Aviso tipo="info">Esta OS é de {o.loja}. Para marcar, troque o seletor de loja.</Aviso>
      )}

      <Cartao>
        <dl className="grid grid-cols-2 gap-4 text-[14px] md:grid-cols-4">
          <div><dt className="rotulo">Produzir</dt><dd className="text-[18px] font-bold">{dataCurta(o.produzir_em)}</dd></div>
          <div><dt className="rotulo">{o.modo === "ENTREGA" ? "Entrega" : "Retirada"}</dt><dd className="text-[18px] font-bold">{quando(o.para_quando)}</dd></div>
          <div><dt className="rotulo">Cliente</dt><dd className="font-semibold">{o.cliente}</dd>
            {o.telefone && <dd className="text-suave">{fone(o.telefone)}</dd>}</div>
          <div><dt className="rotulo">Pagamento</dt>
            <dd className={`font-bold ${o.pagamento.receber ? "text-alerta" : ""}`} id="os-pagamento">{o.pagamento.titulo}</dd>
            <dd className="text-[12.5px] text-suave">{o.pagamento.detalhe}</dd></div>
        </dl>
        {o.modo === "ENTREGA" && o.endereco && <p className="mt-3 text-[14px]"><span className="rotulo">Entrega</span> {o.endereco}</p>}
        {(o.pedido_observacao || o.observacao) && (
          <p className="mt-3 text-[14px]"><span className="rotulo">Observações</span> {[o.pedido_observacao, o.observacao].filter(Boolean).join(" · ")}</p>
        )}
      </Cartao>

      {porSetor(o.itens).map((s) => (
        <Cartao key={s.setor} titulo={s.setor}
                descricao={`${s.linhas.length} ${s.linhas.length === 1 ? "item" : "itens"}`}
                acao={<span className="flex gap-1">
                  {podeMarcar && s.linhas.some((l) => !l.feito_em) && (
                    <button className="btn btn-terciario btn-pequeno" data-acao="marcar-setor"
                            onClick={() => void marcar(s.linhas.filter((l) => !l.feito_em).map((l) => l.id), true)}>Marcar tudo</button>
                  )}
                  {s.id_setor && <button className="btn btn-terciario btn-pequeno" data-acao="imprimir-setor"
                                         onClick={() => imprimir(s.id_setor)}>Imprimir só {s.setor}</button>}
                </span>}>
          <ul className="divide-y divide-linha" data-setor-os={s.setor}>
            {s.linhas.map((i) => <Linha key={i.id} i={i} />)}
          </ul>
        </Cartao>
      ))}
      {separacao && (
        <Cartao titulo="Separação e embalagem">
          <ul><Linha i={{ ...separacao, nome: "Conferido, embalado e etiquetado (validade)" }} /></ul>
        </Cartao>
      )}
      {o.situacao === "PRONTA" && (
        <Aviso tipo="ok">Pronta{o.pronta_em ? ` em ${quando(o.pronta_em)}` : ""}{o.pronta_por_nome ? ` por ${o.pronta_por_nome}` : ""}.
          {" "}O pedido está aguardando a entrega — <Link className="link-acao" href={`/pedidos/${o.id_pedido}`}>abrir o pedido</Link>.</Aviso>
      )}

      {editando && <JanelaAlterar os={o} aoFechar={() => setEditando(false)}
                                  aoFeito={(x, m) => { setO(x); setEditando(false); aviso.sucesso(m); }} />}
    </div>
  );
}

function JanelaAlterar({ os, aoFechar, aoFeito }: {
  os: OrdemServico; aoFechar: () => void; aoFeito: (o: OrdemServico, m: string) => void;
}) {
  const [dia, setDia] = useState(os.produzir_em);
  const [obs, setObs] = useState(os.observacao ?? "");
  const [erro, setErro] = useState("");
  const [salvando, setSalvando] = useState(false);
  async function salvar() {
    setSalvando(true);
    try {
      const r = await alterarOs(os.id, dia, obs.trim() || null);
      aoFeito(r, r.message);
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível salvar");
      setSalvando(false);
    }
  }
  return (
    <Modal titulo={`OS ${os.numero} — dia e observação`} aoFechar={aoFechar} largura="480px"
           rodape={<div className="flex justify-end gap-2">
             <button className="btn btn-secundario" onClick={aoFechar}>Voltar</button>
             <button className="btn btn-primario" id="os-salvar" disabled={salvando || !dia} onClick={() => void salvar()}>Salvar</button>
           </div>}>
      <div className="flex flex-col gap-4">
        <Campo rotulo="Produzir em" dica="Nasce no dia da entrega; adiante quando a produção precisa de mais tempo.">
          <input type="date" className="campo" id="os-dia" value={dia} onChange={(e) => setDia(e.target.value)} />
        </Campo>
        <Campo rotulo="Observação da produção" opcional dica="Sai na OS impressa, junto da observação do pedido.">
          <textarea className="campo" rows={3} maxLength={500} id="os-obs" value={obs} onChange={(e) => setObs(e.target.value)} />
        </Campo>
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
      </div>
    </Modal>
  );
}
