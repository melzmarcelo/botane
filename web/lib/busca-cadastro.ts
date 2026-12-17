import { api } from "@/lib/api";
import { casaBusca } from "@/lib/texto";

/**
 * As fontes de busca de cadastro.
 *
 * Combobox serve até umas dezenas de linhas. Uma casa com dois mil insumos
 * transforma o `<select>` num rolo impossível — e o navegador ainda desiste de
 * desenhar a lista inteira. Aqui a busca vai ao SERVIDOR: digita-se código ou
 * nome, e só o que casa desce.
 *
 * Cada fonte diz de onde vêm os registros e como mostrá-los. Quem usa não
 * precisa saber de rota nem de parâmetro — só escolhe a fonte.
 */

export type ItemBusca = {
  id: number;
  codigo: string | null;
  nome: string;
  /** Linha de baixo no resultado: unidade, categoria, CNPJ… */
  detalhe?: string | null;
  /** Guardado para quem escolhe precisar de mais que id e nome. */
  bruto?: Record<string, unknown>;
};

export type FonteBusca = {
  titulo: string;
  placeholder: string;
  /** Como chamar UMA linha desta fonte, para as frases da tela. */
  singular: string;
  /**
   * 🔑 (17/12/2026) A fonte traz também os INATIVOS, e o campo de busca pergunta "deseja ativar?" quando um
   * deles é escolhido (`BuscaCadastro`). Só as fontes de produto que pedem (`comInativos`).
   */
  reativavel?: boolean;
  /**
   * 🔑 **`offset` existe para a janela PAGINAR de verdade** (09/09/2026,
   * pedido do dono). Antes ela só sabia "mostrar mais": pedia
   * `limite = 25 x pagina` e trazia tudo DESDE O COMEÇO de novo — para chegar
   * ao fim de 3.183 produtos, buscaria os 3.183. Com o deslocamento, cada
   * página é uma página.
   */
  buscar: (
    termo: string,
    limite: number,
    offset?: number,
  ) => Promise<{
    itens: ItemBusca[];
    /**
     * ⚠️ **`null` quer dizer "o servidor nao disse", nao "zero".** O total sai
     * numa consulta separada e SO na primeira pagina — virar a pagina nao muda
     * o total, e recontar custaria a tabela inteira a cada clique. Quem chama
     * guarda o que ja tinha; trocar o nulo por `itens.length` devolve o tamanho
     * da PAGINA e faz o rodape sumir na pagina 2, que foi exatamente o defeito.
     */
    total: number | null;
  }>;
};

/** Reativa o produto inativo escolhido numa busca (`POST /produtos/{id}/reativar`, `cadastros.produtos`). */
export function reativarProduto(id: number) {
  return api.post<{ id: number; message: string }>(`/produtos/${id}/reativar`);
}

type ProdutoBruto = {
  id: number;
  codigo: string;
  nome: string;
  um_estoque: string | null;
  categoria: string | null;
  tipo: string;
  controla_estoque: boolean;
  nome_curto?: string | null;
  ativo?: boolean;
  status?: string | null;
};

/**
 * Produtos. `filtro` recorta o que faz sentido em cada tela — na ficha só entra
 * o que se consome, no ajuste só o que tem estoque.
 */
/**
 * ⚠️ **O recorte vai no `extra`, que e query do SERVIDOR — nao ha filtro de
 * cliente.** Havia um, e ele quebrava a paginacao de duas formas: o total
 * passava a ser o tamanho da PAGINA (entao nunca existia segunda pagina) e uma
 * pagina de 25 com um registro descartado mostrava 24. Recorte que o servidor
 * sabe fazer nao se faz no navegador — `controla_estoque`, `tipo` e
 * `excluir_id` sao parametros de `/produtos`.
 */
export function fonteProdutos(
  extra = "",
  /**
   * 🔑 **O produto pelo NOME CURTO, que é o do PDV** (22/10/2026, pedido do dono: "ao
   * lançar um documento de venda a mão, considerar o nome como o nome curto"). Liga só
   * onde se lança venda: o nome de cadastro desce para o detalhe, para ninguém confundir
   * dois pratos de mesmo nome curto.
   */
  {
    nomeCurto = false,
    comInativos = false,
  }: {
    nomeCurto?: boolean;
    /**
     * 🔑 (17/12/2026, pedido do dono) Lista também os inativos — os ativos primeiro, a API já ordena assim —
     * e o campo pergunta se deseja ativar o inativo escolhido. Ligado na ordem de compra, na solicitação, na
     * transferência e no recebimento. O rascunho já vinha (é ativo); agora leva a marca no detalhe.
     */
    comInativos?: boolean;
  } = {},
): FonteBusca {
  return {
    titulo: "Buscar produto",
    placeholder: "código ou nome",
    singular: "produto",
    reativavel: comInativos,
    async buscar(termo, limite, offset = 0) {
      const q = new URLSearchParams({ limite: String(limite) });
      if (comInativos) q.set("incluir_inativos", "true");
      if (offset) q.set("offset", String(offset));
      if (termo.trim()) q.set("busca", termo.trim());
      const { itens, total } = await api.listar<ProdutoBruto>(
        `/produtos?${q}${extra ? `&${extra}` : ""}`,
      );
      return {
        itens: itens.map((p) => {
          const curto = nomeCurto && p.nome_curto?.trim() && p.nome_curto.trim() !== p.nome
            ? p.nome_curto.trim()
            : null;
          return {
            id: p.id,
            codigo: p.codigo,
            nome: curto ?? p.nome,
            detalhe:
              [p.ativo === false ? "INATIVO" : null, p.status === "RASCUNHO" ? "RASCUNHO" : null,
               curto ? `cadastro: ${p.nome}` : null, p.um_estoque, p.categoria]
                .filter(Boolean).join(" · ") || null,
            bruto: p as unknown as Record<string, unknown>,
          };
        }),
        // ⚠️ Cru, inclusive o nulo: quem chama e que sabe o que ja tinha.
        total,
      };
    },
  };
}

type FornecedorBruto = {
  id: number;
  nome: string;
  nome_fantasia: string | null;
  cnpj: string | null;
  cidade: string | null;
};

export function fonteFornecedores(): FonteBusca {
  return {
    titulo: "Buscar fornecedor",
    placeholder: "nome, fantasia ou CNPJ",
    singular: "fornecedor",
    async buscar(termo, limite, offset = 0) {
      // 🔑 **Só quem VENDE para a casa** (04/09/2026). A tabela de pessoas passou
      // a guardar funcionário e sócio; sem este recorte, o seletor de fornecedor
      // da nota viraria uma lista de gente da casa.
      const q = new URLSearchParams({ limite: String(limite), so_fornecedores: "true" });
      if (offset) q.set("offset", String(offset));
      if (termo.trim()) q.set("busca", termo.trim());
      const { itens, total } = await api.listar<FornecedorBruto>(`/fornecedores?${q}`);
      return {
        itens: itens.map((f) => ({
          id: f.id,
          codigo: f.cnpj,
          nome: f.nome_fantasia || f.nome,
          detalhe: [f.nome_fantasia ? f.nome : null, f.cidade].filter(Boolean).join(" · ") || null,
          bruto: f as unknown as Record<string, unknown>,
        })),
        total,
      };
    },
  };
}

/**
 * Todas as PESSOAS — não só quem vende para a casa.
 *
 * 🔑 **A mesma janela de pesquisa do produto** (04/09/2026, relato do dono:
 * "na busca da pessoa, coloca o mesmo padrão do produto, com o combobox fica
 * ruim a visualização"). Um `<select>` de 800 nomes não se percorre: o nome
 * inteiro não cabe, não há busca, e a política de cupom — que é o motivo de
 * escolher a pessoa — fica invisível.
 *
 * ⚠️ **Sem `so_fornecedores`, de propósito.** Quem se escolhe num cupom é
 * justamente quem NÃO vende para a casa: funcionário, sócio.
 */
export function fontePessoas(): FonteBusca {
  return {
    titulo: "Buscar pessoa",
    placeholder: "nome ou CNPJ",
    singular: "pessoa",
    async buscar(termo, limite, offset = 0) {
      const q = new URLSearchParams({ limite: String(limite) });
      if (offset) q.set("offset", String(offset));
      if (termo.trim()) q.set("busca", termo.trim());
      const { itens, total } = await api.listar<FornecedorBruto>(`/fornecedores?${q}`);
      return {
        itens: itens.map((f) => {
          const p = f as unknown as {
            cupom_base?: string; cupom_desconto_pct?: number; fornecedor?: boolean;
          };
          // 🔑 **A política aparece na LINHA da busca.** Escolher a pessoa muda
          // o valor do cupom; descobrir isso só depois de lançar seria tarde.
          const politica = [
            p.cupom_base === "CUSTO" ? "pelo custo" : null,
            Number(p.cupom_desconto_pct) > 0 ? `${Number(p.cupom_desconto_pct)}% off` : null,
            p.fornecedor ? "fornecedor" : null,
          ].filter(Boolean).join(" · ");
          return {
            id: f.id,
            codigo: f.cnpj,
            nome: f.nome_fantasia || f.nome,
            detalhe: politica || (f.cidade ?? null),
            bruto: f as unknown as Record<string, unknown>,
          };
        }),
        total,
      };
    },
  };
}

/**
 * Fonte a partir de uma lista JÁ CARREGADA.
 *
 * Nem tudo vem do servidor: as fichas homologadas, por exemplo, já estão na
 * tela e são poucas por natureza. A janela de pesquisa é a mesma — o que muda
 * é de onde os registros vêm, e quem usa não precisa saber a diferença.
 */
export function fonteDaLista(
  titulo: string,
  singular: string,
  itens: ItemBusca[],
  placeholder = "código ou nome",
): FonteBusca {
  return {
    titulo,
    placeholder,
    singular,
    async buscar(termo, limite, offset = 0) {
      const casam = itens.filter((i) => casaBusca(`${i.nome} ${i.codigo ?? ""}`, termo));
      // ⚠️ Esta fonte ja tem a lista INTEIRA na memoria (sao poucas por
      // natureza), entao aqui o corte e mesmo no navegador -- e o `total`
      // continua sendo o do filtro, nao o da pagina.
      return { itens: casam.slice(offset, offset + limite), total: casam.length };
    },
  };
}
