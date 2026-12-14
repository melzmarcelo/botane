/**
 * 🔑 De QUEM é o que a tela mostra (09/12/2026, pedido do dono): *"a seleção e a verificação de qual empresa está
 * posicionado não é muito visível, assim como não sabemos bem quais telas são pela empresa toda ou pela loja"*.
 *
 * Quatro respostas, e a faixa no topo de cada tela (`components/faixa-escopo.tsx`) diz qual é:
 * - **loja** (o padrão): o dado é da loja do seletor — saldo, venda, nota, reserva, vale, CMV…
 * - **empresa**: cadastro único, vale para todas as lojas — produto, ficha, pessoa, usuário, papel…
 * - **rede**: soma ou mostra todas as lojas — Rede, base de clientes, auditoria…
 * - **escolha**: a loja, e a tela deixa ver outra loja ou a rede sem trocar o seletor
 *   (`components/escolha-de-lojas.tsx` + `?lojas=` na API, `seguranca.lojas_da_consulta`).
 * Telas pessoais (perfil, senha) não levam faixa.
 *
 * ⚠️ É pelo CAMINHO, com o prefixo mais longo vencendo: `/produtos/123` herda de `/produtos`. A classificação foi
 * conferida contra a API (quem usa `unidade_atual`) e o banco (quem tem `id_unidade`) — ver
 * `docs/memoria/administrativo.md`, "De quem é a tela". Tela nova que não for da loja entra aqui.
 */
export type Escopo = "loja" | "empresa" | "rede" | "escolha" | "pessoal";

/** `padraoRede`: tela de escolha que, sem `?lojas=`, mostra a REDE (e não a loja do seletor). */
/** `exato`: só o próprio caminho, sem as subpáginas (a lista do Patrimônio é de escolha; a ficha do bem, não). */
type Regra = { escopo: Escopo; nota?: string; padraoRede?: boolean; exato?: boolean };

const REGRAS: Record<string, Regra> = {
  // Cadastros da casa: um só para todas as lojas.
  "/produtos": { escopo: "empresa", nota: "o cadastro é um só; saldo, custo e preço mostrados são da loja do seletor" },
  "/fichas": { escopo: "empresa", nota: "a receita é uma só; o custo é calculado com os preços da loja do seletor" },
  "/fornecedores": { escopo: "empresa" },
  "/cadastros": { escopo: "empresa", nota: "os locais de estoque são de cada loja" },
  "/usuarios": { escopo: "empresa", nota: "cada usuário pode ter papéis numa loja ou em todas" },
  "/papeis": { escopo: "empresa" },
  "/empresa": { escopo: "empresa" },
  "/lojas": { escopo: "empresa" },
  "/liberacao": { escopo: "empresa" },
  // A rede: soma ou mostra todas as lojas.
  "/rede": { escopo: "rede" },
  "/auditoria": { escopo: "rede", nota: "o registro de todas as lojas" },
  "/reservas/clientes": { escopo: "rede", nota: "a base de clientes é única da rede (um cadastro por telefone)" },
  "/fidelidade/configuracao": { escopo: "rede", nota: "o programa de fidelidade é um só para a rede" },
  // A tela escolhe a loja (ou a rede) por conta própria.
  "/reservas/app/metricas": { escopo: "escolha" },
  "/reservas/painel": { escopo: "escolha" },
  // 🔑 1.3.76: as de prioridade baixa. A agenda de outra loja é SÓ PARA VER, e sem rede (uma loja de cada vez).
  "/reservas/agenda": { escopo: "escolha", nota: "outra loja só para ver; marcar e alterar ficam na loja do seletor" },
  "/vales/emissao": { escopo: "escolha", nota: "emitir fica na loja do seletor; a lista mostra outra loja ou a rede — escolha logo abaixo" },
  "/fidelidade/painel": { escopo: "escolha", padraoRede: true,
                          nota: "os números e gráficos podem ser de uma loja só; a lista de participantes é da rede" },
  "/pedidos": { escopo: "escolha", nota: "a lista mostra outra loja ou a rede — escolha logo abaixo" },
  "/pedidos/painel": { escopo: "loja" },
  // 215: orçamento e pedido digitado são da loja do seletor.
  "/pedidos/orcamentos": { escopo: "loja" },
  "/pedidos/novo": { escopo: "loja" },
  "/pedidos/creditos": { escopo: "escolha", nota: "ver outra loja ou a rede — escolha logo abaixo; devolver, só na loja do seletor" },
  // 🔑 1.3.74: as telas de prioridade média. Contas a pagar e a lista do Patrimônio são SÓ PARA VER na outra loja.
  "/vendas/painel": { escopo: "escolha" },
  "/financeiro/painel": { escopo: "escolha" },
  "/financeiro/fluxo": { escopo: "escolha", nota: "na rede, o fluxo de cada loja (taxas e previsão dela) somado — escolha logo abaixo" },
  "/financeiro/pagar": { escopo: "escolha", nota: "outra loja ou a rede só para ver; pagar e lançar ficam na loja do seletor" },
  "/etiquetas/painel": { escopo: "escolha" },
  "/patrimonio": { escopo: "escolha", exato: true, nota: "outra loja ou a rede só para ver; a ficha do bem abre na loja do seletor" },
  "/patrimonio/valor": { escopo: "escolha" },
  "/vales/uso": { escopo: "loja", nota: "o vale vale em todas as lojas; a baixa fica registrada nesta loja" },
  "/cmv": { escopo: "escolha", nota: "na rede, a conta e a quebra somam as lojas; as outras abas são de uma loja" },
  "/notificacoes": { escopo: "escolha", nota: "a loja é escolhida no topo da própria tela" },
  // Pessoais.
  "/perfil": { escopo: "pessoal" },
  "/trocar-senha": { escopo: "pessoal" },
  "/meu-consumo": { escopo: "pessoal" },
  "/ajuda": { escopo: "pessoal" },
};

export function escopoDaTela(caminho: string): Regra {
  let melhor: string | null = null;
  for (const prefixo of Object.keys(REGRAS)) {
    const casa = caminho === prefixo || (!REGRAS[prefixo].exato && caminho.startsWith(prefixo + "/"));
    if (casa && (!melhor || prefixo.length > melhor.length)) {
      melhor = prefixo;
    }
  }
  return melhor ? REGRAS[melhor] : { escopo: "loja" };
}

/**
 * 🔑 Cada loja com uma COR, na etiqueta do topo e na faixa: trocar de loja muda a cor da tela inteira, o que se
 * percebe sem ler. Pela ordem da matriz primeiro, depois o id — a mesma em todo lugar e para todo mundo.
 * As cores são as da paleta (a erva e a segunda série dos gráficos), mais duas conferidas no mesmo contraste.
 */
const CORES = [
  { forte: "var(--color-erva)", claro: "var(--color-erva-claro)" },
  // ⚠️ A segunda é o AZUL, não o âmbar: âmbar é a cor de "atenção" do sistema, e a filial pareceria um alerta.
  { forte: "#2f5f8a", claro: "#e2ecf5" },
  { forte: "#8a5d12", claro: "#f6ecd9" },
  { forte: "#7a3f6e", claro: "#f2e5ef" },
];

export function corDaLoja(id: number, lojas: { id: number; matriz: boolean }[]) {
  const ordem = [...lojas].sort((a, b) => Number(b.matriz) - Number(a.matriz) || a.id - b.id);
  const i = Math.max(0, ordem.findIndex((l) => l.id === id));
  return CORES[i % CORES.length];
}
