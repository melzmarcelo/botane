"use client";

import { useMemo, useState } from "react";

import { useAviso } from "@/components/aviso-flutuante";
import { Aviso, Campo, SeletorDeArquivo } from "@/components/ui";
import { fonteFornecedores } from "@/lib/busca-cadastro";
import { reduzirFoto } from "@/lib/imagem";
import { registrarRecebimento } from "@/lib/recebimentos";
import { envioIncerto } from "@/lib/tarefas";

import { BotaoPrincipal, BuscaDeToque, Opcao, Pronto, TelaTarefa } from "../pecas";

/**
 * Avisar que uma nota chegou (172), com a mesma rota da tela completa de recebimentos.
 *
 * ⚠️ Não usa a chave de envio: a foto vai junto, e o rascunho não a guarda. Quem barra a segunda
 * vez é o servidor, pelo número e o fornecedor, e a tela pergunta antes de repetir.
 */
const hojeIso = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);

export default function PaginaNota() {
  const aviso = useAviso();
  const fonte = useMemo(() => fonteFornecedores(), []);
  const [foto, setFoto] = useState<File | null>(null);
  const [numero, setNumero] = useState("");
  const [fornecedor, setFornecedor] = useState<{ id: number | null; nome: string } | null>(null);
  const [escrevendo, setEscrevendo] = useState<string | null>(null);
  const [data, setData] = useState(hojeIso());
  const [repetida, setRepetida] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [feito, setFeito] = useState("");

  const falta = !numero.trim() ? "Escreva o número da nota" : !fornecedor ? "Diga de quem é a nota"
    : !data ? "Diga a data da nota" : "";
  const mudou = () => setRepetida("");

  async function registrar(mesmoAssim = false) {
    if (!fornecedor) return;
    setOcupado(true);
    try {
      const fd = new FormData();
      fd.append("numero_nota", numero.trim());
      fd.append("data_nota", data);
      if (fornecedor.id) fd.append("id_fornecedor", String(fornecedor.id));
      else fd.append("fornecedor_texto", fornecedor.nome);
      if (mesmoAssim) fd.append("mesmo_assim", "true");
      if (foto) fd.append("foto", await reduzirFoto(foto));
      setFeito((await registrarRecebimento(fd)).message);
      setFoto(null); setNumero(""); setFornecedor(null); setEscrevendo(null); setData(hojeIso()); setRepetida("");
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Não foi possível registrar";
      if (/já foi registrada/.test(msg)) setRepetida(msg);
      else if (envioIncerto(e)) aviso.erro("Não deu para confirmar. Toque de novo: se já tiver sido gravada, a tela avisa.");
      else aviso.erro(msg);
    } finally {
      setOcupado(false);
    }
  }

  if (feito) {
    return (
      <TelaTarefa titulo="Receber nota">
        <Pronto mensagem={feito}>
          <button type="button" className="btn btn-primario min-h-[52px]" onClick={() => setFeito("")}>
            Registrar outra nota
          </button>
        </Pronto>
      </TelaTarefa>
    );
  }

  const escrito = (escrevendo ?? "").trim();
  return (
    <TelaTarefa titulo="Chegou uma nota" rodape={repetida ? (
      <>
        <p className="text-[14.5px] text-alerta" id="nota-repetida">{repetida} É outra entrega?</p>
        <div className="grid grid-cols-2 gap-2">
          <button type="button" className="btn btn-secundario min-h-[52px]" onClick={mudou}>Não, é a mesma</button>
          <button type="button" className="btn btn-primario min-h-[52px]" id="nota-mesmo-assim" disabled={ocupado}
                  onClick={() => void registrar(true)}>É outra</button>
        </div>
      </>
    ) : (
      <BotaoPrincipal id="nota-enviar" ocupado={ocupado} disabled={!!falta} onClick={() => void registrar()}>
        {falta || "Registrar a nota"}
      </BotaoPrincipal>
    )}>
      <Campo rotulo="Foto da nota" opcional>
        <SeletorDeArquivo id="nota-foto" accept="image/*" arquivo={foto} onEscolher={setFoto}
                          rotulo="Tirar ou escolher foto" />
      </Campo>
      <Campo rotulo="Número da nota">
        <input id="nota-numero" className="campo h-[52px]" inputMode="numeric" maxLength={30} autoComplete="off"
               value={numero} onChange={(e) => { setNumero(e.target.value); mudou(); }} />
      </Campo>
      {fornecedor ? (
        <Opcao titulo={fornecedor.nome} detalhe="Toque para trocar o fornecedor" marcada data-fornecedor="escolhido"
               onClick={() => { setFornecedor(null); mudou(); }} />
      ) : escrevendo === null ? (
        <>
          <BuscaDeToque id="nota-fornecedor" fonte={fonte} rotulo="De quem é a nota?"
                        aoEscolher={(f) => setFornecedor({ id: f.id, nome: f.nome })} />
          <button type="button" className="btn btn-secundario min-h-[52px]" id="nota-escrever"
                  onClick={() => setEscrevendo("")}>
            Não achei: escrever o nome
          </button>
        </>
      ) : (
        <section className="cartao flex flex-col gap-3 p-4">
          <Campo rotulo="Nome do fornecedor">
            <input id="nota-fornecedor-texto" className="campo h-[52px]" autoFocus maxLength={120} value={escrevendo}
                   onChange={(e) => setEscrevendo(e.target.value)} />
          </Campo>
          <div className="grid grid-cols-2 gap-2">
            <button type="button" className="btn btn-secundario" onClick={() => setEscrevendo(null)}>Cancelar</button>
            <button type="button" className="btn btn-primario" id="nota-usar-nome" disabled={!escrito}
                    onClick={() => setFornecedor({ id: null, nome: escrito })}>Usar este nome</button>
          </div>
        </section>
      )}
      <Campo rotulo="Data da nota">
        <input id="nota-data" type="date" className="campo h-[52px]" value={data} max={hojeIso()}
               onChange={(e) => { setData(e.target.value); mudou(); }} />
      </Campo>
      <Aviso tipo="info">Isto só avisa que a nota chegou. Quem lança no estoque é o responsável pelas notas.</Aviso>
    </TelaTarefa>
  );
}
