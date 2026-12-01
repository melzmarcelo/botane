"use client";

import { useEffect, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Campo } from "@/components/ui";
import { fonteProdutos } from "@/lib/busca-cadastro";
import { qtd, textoParaNumero } from "@/lib/numeros";
import { useSessao } from "@/lib/sessao";
import {
  costumeDe, desfazerEnvio, enviarPerda, foraDoComum, type LocalComSaldo, locaisDaLoja, motivosDePerda, ondeTem,
  useRascunho,
} from "@/lib/tarefas";

import { BotaoPrincipal, BuscaDeToque, ConfereQuantidade, Grupo, Opcao, Pronto, Quantidade, TelaTarefa } from "../pecas";

/**
 * Registrar perda em poucos toques (172): o produto, de onde, quanto, por quê e o que aconteceu.
 *
 * 🔴 **De onde sai nunca é adivinhado**, como em Transferir: com um local só, ele vem escolhido e
 * à vista; com mais de um, a pessoa escolhe.
 */
type Rascunho = {
  produto: { id: number; nome: string; um: string; locais: LocalComSaldo[]; semSaldo: boolean; costume: number | null } | null;
  local: LocalComSaldo | null;
  quantidade: string;
  motivo: number | null;
  obs: string;
};
const VAZIO: Rascunho = { produto: null, local: null, quantidade: "", motivo: null, obs: "" };
const PRODUTOS = fonteProdutos("controla_estoque=true");

export default function PaginaPerda() {
  const aviso = useAviso();
  const { unidade } = useSessao();
  const { dados, setDados, limpar, enviar } = useRascunho<Rascunho>("perda", VAZIO);
  const { produto, local, quantidade, motivo, obs } = dados;
  const [motivos, setMotivos] = useState<{ id: number; nome: string }[]>([]);
  const [erro, setErro] = useState("");
  const [conferido, setConferido] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [feito, setFeito] = useState<{ id_envio: number; message: string } | null>(null);

  useEffect(() => {
    motivosDePerda().then(setMotivos)
      .catch((e) => setErro(e instanceof Error ? e.message : "Falha ao carregar os motivos"));
  }, []);

  async function escolher(id: number, nome: string, um: string) {
    try {
      const [onde, costume] = await Promise.all([
        ondeTem(id), costumeDe("perda", id).catch(() => null)]);
      const com = onde.filter((l) => Number(l.quantidade) > 0);
      const locais = com.length ? com : (await locaisDaLoja())
        .filter((l) => l.id_unidade === unidade)
        .map((l) => ({ id_local: l.id, local: l.nome, quantidade: 0 }));
      setDados({ ...VAZIO, produto: { id, nome, um, locais, semSaldo: !com.length, costume },
                 // ⚠️ Só vem escolhido quando há saldo num lugar só.
                 local: com.length === 1 ? com[0] : null });
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não deu para ver onde o produto está");
    }
  }

  if (feito) {
    return (
      <TelaTarefa titulo="Registrar perda">
        <Pronto mensagem={feito.message}>
          <button type="button" className="btn btn-primario min-h-[52px]" onClick={() => setFeito(null)}>
            Registrar outra
          </button>
          <button type="button" className="btn btn-terciario" id="tarefa-desfazer"
                  onClick={() => {
                    desfazerEnvio(feito.id_envio)
                      .then((r) => { aviso.sucesso(r.message); setFeito(null); })
                      .catch((x) => aviso.erro(x instanceof Error ? x.message : "Não foi possível desfazer"));
                  }}>
            Errei, desfazer
          </button>
        </Pronto>
      </TelaTarefa>
    );
  }

  if (!produto) {
    return (
      <TelaTarefa titulo="O que se perdeu?">
        {erro && <Aviso tipo="erro">{erro}</Aviso>}
        <BuscaDeToque id="perda-busca" fonte={PRODUTOS} rotulo="Qual produto?"
                      aoEscolher={(i) => void escolher(i.id, i.nome, (i.bruto?.um_estoque as string | null) ?? "")} />
      </TelaTarefa>
    );
  }

  const n = textoParaNumero(quantidade) ?? 0;
  const demais = foraDoComum(n, produto.costume);
  const falta = !local ? "Diga de onde saiu" : n <= 0 ? "Diga quanto se perdeu"
    : demais && conferido !== quantidade ? "Confira a quantidade"
      : !motivo ? "Escolha o motivo" : !obs.trim() ? "Conte o que aconteceu" : "";

  async function registrar() {
    setOcupado(true);
    try {
      const r = await enviar((chave) => enviarPerda({
        chave, id_produto: produto!.id, id_local: local!.id_local, quantidade: n,
        id_motivo_perda: motivo, observacao: obs.trim(),
      }));
      setFeito(r);
      limpar();
      setConferido("");
    } catch (e) {
      aviso.erro(e instanceof Error ? e.message : "Não foi possível registrar");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <TelaTarefa titulo={produto.nome} aoVoltar={limpar} rodape={
      <BotaoPrincipal id="perda-enviar" ocupado={ocupado} disabled={!!falta} onClick={() => void registrar()}>
        {falta || `Registrar perda de ${qtd(n)} ${produto.um}`}
      </BotaoPrincipal>
    }>
      {erro && <Aviso tipo="erro">{erro}</Aviso>}
      <Grupo titulo="De onde saiu?">
        {produto.semSaldo && (
          <Aviso tipo="info">O sistema não tem saldo deste produto. O saldo vai ficar <b>negativo</b>.</Aviso>
        )}
        {produto.locais.map((l) => (
          <Opcao key={l.id_local} data-local={l.id_local} titulo={l.local}
                 marcada={local?.id_local === l.id_local}
                 detalhe={produto.semSaldo ? undefined : `tem ${qtd(l.quantidade)} ${produto.um}`}
                 onClick={() => setDados((d) => ({ ...d, local: l }))} />
        ))}
      </Grupo>
      <Grupo titulo="Quanto se perdeu?">
        <Quantidade rotulo="Quantidade perdida" um={produto.um} valor={quantidade}
                    aoMudar={(v) => setDados((d) => ({ ...d, quantidade: v }))} />
        {!!local && !produto.semSaldo && n > Number(local.quantidade) && (
          <p className="text-[14px] text-alerta">É mais do que o sistema tem neste local.</p>
        )}
        {demais && (
          <ConfereQuantidade texto={`O costume é ${qtd(produto.costume)} ${produto.um}.`}
                             conferido={conferido === quantidade}
                             aoConferir={(v) => setConferido(v ? quantidade : "")} />
        )}
      </Grupo>
      <Grupo titulo="Por quê?">
        {motivos.map((m) => (
          <Opcao key={m.id} data-motivo={m.id} titulo={m.nome} marcada={motivo === m.id}
                 onClick={() => setDados((d) => ({ ...d, motivo: m.id }))} />
        ))}
      </Grupo>
      <Campo rotulo="O que aconteceu?">
        <input id="perda-obs" className="campo h-[52px]" maxLength={240} value={obs}
               placeholder="Ex.: caiu na entrega" onChange={(e) => setDados((d) => ({ ...d, obs: e.target.value }))} />
      </Campo>
    </TelaTarefa>
  );
}
