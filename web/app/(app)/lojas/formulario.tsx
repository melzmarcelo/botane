"use client";

import { FormEvent, useEffect, useState } from "react";

import { Campo, Cartao } from "@/components/ui";
import { mascaraCnpj } from "@/lib/cadastros";


/**
 * O cadastro de uma loja — o mesmo formulário para criar e para corrigir.
 *
 * 🔑 **Empresa e loja são coisas diferentes, e as duas existem.** A empresa é a
 * marca e a identidade do grupo (razão social, CNPJ do grupo, a logo do timbre);
 * a LOJA é cada ponto, com **CNPJ próprio**, endereço e telefone. Todo movimento
 * do sistema nasce carimbado com a loja — razão, nota, venda, inventário e
 * fechamento —, e é por isso que ela precisa de cadastro de verdade, não de um
 * nome solto.
 *
 * ⚠️ **A mesma forma nas duas telas**, para o olho reconhecer: criar e corrigir
 * uma loja não são momentos diferentes o bastante para justificar dois desenhos.
 */

export type LojaForm = {
  nome: string;
  apelido: string;
  cnpj: string;
  inscricao_estadual: string;
  matriz: boolean;
  ativo: boolean;
  cep: string;
  logradouro: string;
  numero: string;
  complemento: string;
  bairro: string;
  cidade: string;
  uf: string;
  telefone: string;
  email: string;
  mesas: string;
  /** Os botões do Hub do Cardápio Vivo (114). */
  google_avaliacao_url: string;
  /** 186: o link do lugar no Google Maps (o Como chegar do site). */
  maps_url: string;
  wifi_rede: string;
  wifi_senha: string;
  /** 189: a chave Pix da loja — vale-presente e pedidos pelo app usam esta. */
  pix_tipo_chave: string;
  pix_chave: string;
  pix_recebedor: string;
  pix_cidade: string;
};

/** Os tipos de chave do Pix (os mesmos de `services/pix.py`). */
export const TIPOS_DE_CHAVE_PIX: Record<string, string> = {
  CPF: "CPF", CNPJ: "CNPJ", TELEFONE: "Telefone", EMAIL: "E-mail", ALEATORIA: "Chave aleatória",
};
/** Os limites do próprio Pix: passar disso faz o banco recusar o QR. */
export const PIX_MAX_RECEBEDOR = 25;
export const PIX_MAX_CIDADE = 15;

export const LOJA_VAZIA: LojaForm = {
  nome: "",
  apelido: "",
  cnpj: "",
  inscricao_estadual: "",
  matriz: false,
  ativo: true,
  cep: "",
  logradouro: "",
  numero: "",
  complemento: "",
  bairro: "",
  cidade: "",
  uf: "",
  telefone: "",
  email: "",
  mesas: "",
  google_avaliacao_url: "",
  maps_url: "",
  wifi_rede: "",
  wifi_senha: "",
  pix_tipo_chave: "",
  pix_chave: "",
  pix_recebedor: "",
  pix_cidade: "",
};

/** O que vai para a API: campo vazio vira nulo, e `mesas` vira número. */
export function corpoDaLoja(f: LojaForm) {
  const texto = (v: string) => v.trim() || null;
  return {
    nome: f.nome.trim(),
    apelido: texto(f.apelido),
    cnpj: texto(f.cnpj),
    inscricao_estadual: texto(f.inscricao_estadual),
    matriz: f.matriz,
    ativo: f.ativo,
    cep: texto(f.cep),
    logradouro: texto(f.logradouro),
    numero: texto(f.numero),
    complemento: texto(f.complemento),
    bairro: texto(f.bairro),
    cidade: texto(f.cidade),
    uf: texto(f.uf)?.toUpperCase() ?? null,
    telefone: texto(f.telefone),
    email: texto(f.email),
    mesas: f.mesas.trim() ? Number(f.mesas) : null,
    google_avaliacao_url: texto(f.google_avaliacao_url),
    maps_url: texto(f.maps_url),
    wifi_rede: texto(f.wifi_rede),
    wifi_senha: texto(f.wifi_senha),
    pix_tipo_chave: texto(f.pix_tipo_chave),
    pix_chave: texto(f.pix_chave),
    pix_recebedor: texto(f.pix_recebedor),
    pix_cidade: texto(f.pix_cidade),
  };
}

export default function FormularioLoja({
  valor,
  aoTrocar,
  aoSalvar,
  ocupado,
  rotuloSalvar,
  podeEditar,
  eraMatriz,
}: {
  valor: LojaForm;
  aoTrocar: (f: LojaForm) => void;
  aoSalvar: () => void;
  ocupado: boolean;
  rotuloSalvar: string;
  podeEditar: boolean;
  /** Já é a matriz hoje — e aí a caixinha não se desmarca sozinha. */
  eraMatriz?: boolean;
}) {
  const [avisoCnpj, setAvisoCnpj] = useState("");
  const troca = (campo: keyof LojaForm, v: string | boolean) =>
    aoTrocar({ ...valor, [campo]: v } as LojaForm);

  // ⚠️ O CNPJ é o que separa uma loja da outra na integração com o PDV, e a
  // conferência por lote compara só os DÍGITOS. Avisa, não trava: cadastro pela
  // metade é o estado normal no primeiro dia.
  useEffect(() => {
    const so = valor.cnpj.replace(/\D/g, "");
    setAvisoCnpj(so && so.length !== 14 ? "O CNPJ tem 14 dígitos." : "");
  }, [valor.cnpj]);

  function enviar(e: FormEvent) {
    e.preventDefault();
    aoSalvar();
  }

  return (
    <form className="flex flex-col gap-6" onSubmit={enviar}>
      <Cartao
        titulo="Identificação"
        descricao="Como a loja se chama e por qual CNPJ ela responde."
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <Campo rotulo="Nome" className="sm:col-span-2">
            <input
              className="campo"
              required
              minLength={2}
              maxLength={120}
              disabled={!podeEditar}
              value={valor.nome}
              onChange={(e) => troca("nome", e.target.value)}
            />
          </Campo>
          <Campo
            rotulo="Apelido"
            dica="O nome curto: é ele que aparece no seletor de loja e na visão da rede."
          >
            <input
              className="campo"
              maxLength={40}
              disabled={!podeEditar}
              placeholder="Matriz"
              value={valor.apelido}
              onChange={(e) => troca("apelido", e.target.value)}
            />
          </Campo>
          <Campo rotulo="Mesas" dica="Opcional.">
            <input
              className="campo mono"
              type="number"
              min={0}
              disabled={!podeEditar}
              value={valor.mesas}
              onChange={(e) => troca("mesas", e.target.value)}
            />
          </Campo>
          <Campo
            rotulo="CNPJ"
            dica={avisoCnpj || "É por ele que o envio ao PDV confere de quem é a conta."}
          >
            <input
              className="campo mono"
              disabled={!podeEditar}
              value={valor.cnpj}
              onChange={(e) => troca("cnpj", mascaraCnpj(e.target.value))}
            />
          </Campo>
          <Campo rotulo="Inscrição estadual">
            <input
              className="campo mono"
              disabled={!podeEditar}
              value={valor.inscricao_estadual}
              onChange={(e) => troca("inscricao_estadual", e.target.value)}
            />
          </Campo>
        </div>

        <div className="mt-4 flex flex-col gap-3 border-t border-linha pt-4">
          <label className="flex items-start gap-2">
            <input
              type="checkbox"
              className="mt-0.5 h-4 w-4 accent-erva"
              disabled={!podeEditar || eraMatriz}
              checked={valor.matriz}
              onChange={(e) => troca("matriz", e.target.checked)}
            />
            <span className="text-[14px] leading-snug">
              é a matriz
              {/* ⚠️ Só UMA é matriz: marcar esta desmarca a outra, e quem faz
                  isso é o servidor. Desmarcar a atual deixaria a casa sem
                  nenhuma — e a matriz é a resposta padrão de quem não escolheu
                  loja. */}
              <span className="block text-[12.5px] text-suave">
                {eraMatriz
                  ? "Esta já é a matriz. Para trocar, marque a caixa na outra loja."
                  : "Marcar aqui tira a marca da loja que é matriz hoje."}
              </span>
            </span>
          </label>
          <label className="flex items-start gap-2">
            <input
              type="checkbox"
              className="mt-0.5 h-4 w-4 accent-erva"
              disabled={!podeEditar}
              checked={valor.ativo}
              onChange={(e) => troca("ativo", e.target.checked)}
            />
            <span className="text-[14px] leading-snug">
              ativa
              <span className="block text-[12.5px] text-suave">
                Loja inativa sai do seletor e da visão da rede. O que ela já movimentou fica.
              </span>
            </span>
          </label>
        </div>
      </Cartao>

      <Cartao titulo="Endereço e contato" descricao="Sai no cabeçalho dos PDFs desta loja.">
        <div className="grid gap-4 sm:grid-cols-6">
          <Campo rotulo="CEP" className="sm:col-span-2">
            <input
              className="campo mono"
              maxLength={9}
              disabled={!podeEditar}
              value={valor.cep}
              onChange={(e) => troca("cep", e.target.value)}
            />
          </Campo>
          <Campo rotulo="Logradouro" className="sm:col-span-4">
            <input
              className="campo"
              disabled={!podeEditar}
              value={valor.logradouro}
              onChange={(e) => troca("logradouro", e.target.value)}
            />
          </Campo>
          <Campo rotulo="Número" className="sm:col-span-1">
            <input
              className="campo"
              disabled={!podeEditar}
              value={valor.numero}
              onChange={(e) => troca("numero", e.target.value)}
            />
          </Campo>
          <Campo rotulo="Complemento" className="sm:col-span-2">
            <input
              className="campo"
              disabled={!podeEditar}
              value={valor.complemento}
              onChange={(e) => troca("complemento", e.target.value)}
            />
          </Campo>
          <Campo rotulo="Bairro" className="sm:col-span-3">
            <input
              className="campo"
              disabled={!podeEditar}
              value={valor.bairro}
              onChange={(e) => troca("bairro", e.target.value)}
            />
          </Campo>
          <Campo rotulo="Cidade" className="sm:col-span-4">
            <input
              className="campo"
              disabled={!podeEditar}
              value={valor.cidade}
              onChange={(e) => troca("cidade", e.target.value)}
            />
          </Campo>
          {/* ⚠️ A UF só aparece ATRÁS da cidade no timbre — sozinha, viraria uma
              linha de endereço escrita "SC". */}
          <Campo rotulo="UF" className="sm:col-span-2">
            <input
              className="campo mono uppercase"
              maxLength={2}
              disabled={!podeEditar}
              value={valor.uf}
              onChange={(e) => troca("uf", e.target.value)}
            />
          </Campo>
          <Campo rotulo="Telefone" className="sm:col-span-3">
            <input
              className="campo mono"
              disabled={!podeEditar}
              value={valor.telefone}
              onChange={(e) => troca("telefone", e.target.value)}
            />
          </Campo>
          <Campo rotulo="E-mail" className="sm:col-span-3">
            <input
              className="campo"
              type="email"
              disabled={!podeEditar}
              value={valor.email}
              onChange={(e) => troca("email", e.target.value)}
            />
          </Campo>
        </div>
      </Cartao>

      {/* 🔑 **Os WhatsApps da loja** (143) moraram aqui até a 146: com a conexão de cada número
          com a Meta, a lista foi para Administração ▸ WhatsApp — um lugar só (pedido do dono, 30/10/2026).
          ⚠️ O cadastro NÃO manda mais `whatsapps`: gravar a loja não mexe nos números. */}
      <p className="text-[13px] text-suave" id="whatsapps-na-aba">
        Os números de WhatsApp da loja, e a conexão de cada um com a Meta, ficam em{" "}
        <b>Administração ▸ WhatsApp</b> (numa loja nova, depois de criá-la).
      </p>

      {/* 🔑 Cardápio Vivo (114): o que os botões do Hub da mesa mostram. Ligar cada botão é
          em Portal de Clientes ▸ Catálogos ▸ Cardápio Vivo. */}
      <Cartao titulo="Site e cardápio da mesa"
              descricao="O que o site da casa e a tela de entrada do Cardápio Vivo mostram: como chegar, avaliar e o Wi-Fi.">
        <div className="grid gap-4 sm:grid-cols-6">
          {/* 🔑 186 (04/12/2026, pedido do dono): o link do LUGAR no mapa — o "Como chegar" do site leva a ele. */}
          <Campo rotulo="Link do lugar no Google Maps (Como chegar)" className="sm:col-span-6" opcional
                 dica="No Google Maps, abra a casa → Compartilhar → copiar o link (ou copie o endereço da barra). Sem ele, o site usa o ponto do mapa ou o endereço.">
            <input className="campo mono" disabled={!podeEditar} placeholder="https://www.google.com/maps/place/…"
                   id="loja-maps-url" value={valor.maps_url} onChange={(e) => troca("maps_url", e.target.value)} />
          </Campo>
          <Campo rotulo="Link de avaliação no Google" className="sm:col-span-6" opcional
                 dica="No Perfil da Empresa no Google: “Pedir avaliações” → copiar o link, ou o link do lugar no Maps aberto nas avaliações (começa com https://).">
            <input className="campo mono" disabled={!podeEditar} placeholder="https://g.page/r/…/review"
                   value={valor.google_avaliacao_url} onChange={(e) => troca("google_avaliacao_url", e.target.value)} />
          </Campo>
          <Campo rotulo="Wi-Fi: nome da rede" className="sm:col-span-3" opcional>
            <input className="campo" disabled={!podeEditar} value={valor.wifi_rede}
                   onChange={(e) => troca("wifi_rede", e.target.value)} />
          </Campo>
          <Campo rotulo="Wi-Fi: senha" className="sm:col-span-3" opcional dica="A rede de CLIENTES — o cliente vê e copia.">
            <input className="campo mono" disabled={!podeEditar} value={valor.wifi_senha}
                   onChange={(e) => troca("wifi_senha", e.target.value)} />
          </Campo>
        </div>
      </Cartao>

      {/* 🔑 189 (05/12/2026, pedido do dono): "coloca o campo pix no cadastro da loja, aí vale em todos os locais
          que vão ser utilizados o pix" — o vale-presente pelo site e os pedidos pelo app. */}
      <Cartao titulo="Chave Pix"
              descricao="Onde o cliente paga pelo site: o vale-presente e os pedidos pelo app usam esta chave.">
        <div className="grid gap-4 sm:grid-cols-6" id="loja-pix">
          <Campo rotulo="Tipo da chave" className="sm:col-span-2" opcional>
            <select className="campo" id="loja-pix-tipo" disabled={!podeEditar} value={valor.pix_tipo_chave}
                    onChange={(e) => troca("pix_tipo_chave", e.target.value)}>
              <option value="">escolha…</option>
              {Object.entries(TIPOS_DE_CHAVE_PIX).map(([v, r]) => <option key={v} value={v}>{r}</option>)}
            </select>
          </Campo>
          <Campo rotulo="Chave Pix" className="sm:col-span-4" opcional>
            <input className="campo mono" id="loja-pix-chave" disabled={!podeEditar} maxLength={120} autoComplete="off"
                   value={valor.pix_chave} onChange={(e) => troca("pix_chave", e.target.value)} />
          </Campo>
          <Campo rotulo="Nome de quem recebe" className="sm:col-span-4" opcional
                 dica={`Como aparece no app do banco. Até ${PIX_MAX_RECEBEDOR} letras.`}>
            <input className="campo" id="loja-pix-recebedor" disabled={!podeEditar} maxLength={PIX_MAX_RECEBEDOR}
                   value={valor.pix_recebedor} onChange={(e) => troca("pix_recebedor", e.target.value)} />
          </Campo>
          <Campo rotulo="Cidade" className="sm:col-span-2" opcional dica={`Até ${PIX_MAX_CIDADE} letras.`}>
            <input className="campo" id="loja-pix-cidade" disabled={!podeEditar} maxLength={PIX_MAX_CIDADE}
                   value={valor.pix_cidade} onChange={(e) => troca("pix_cidade", e.target.value)} />
          </Campo>
        </div>
        <p className="mt-3 text-[12.5px] text-suave">
          O Pix só aparece para o cliente com os quatro campos preenchidos. O sistema não vê o pagamento: a casa confere
          no banco antes de confirmar.
        </p>
      </Cartao>

      {podeEditar && (
        <div className="flex justify-end">
          <button className="btn btn-primario" id="loja-salvar" aria-busy={ocupado} disabled={ocupado}>
            {ocupado ? "Salvando…" : rotuloSalvar}
          </button>
        </div>
      )}
    </form>
  );
}
