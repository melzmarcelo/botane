import type { NomeIcone } from "./icones";

/**
 * As telas do sistema, e em que grupo cada uma mora.
 *
 * 🔑 **Saiu do `layout.tsx` em 15/09/2026**, quando a busca por Ctrl+K nasceu:
 * a mesma lista passou a servir a TRÊS peças — o menu lateral, a paleta de
 * busca (os atalhos fixados saíram em 05/10/2026). Lista de navegação duplicada é lista que
 * diverge: a tela nova entra no menu, não entra na busca, e a busca vira uma
 * coisa em que não se confia.
 */
export type ItemMenu = {
  href: string;
  nome: string;
  icone: NomeIcone;
  /** `chave` pode ser uma lista: a tela de Ajustes serve a quatro permissões e
      quem tem só a de perda também precisa chegar nela. */
  chave?: string | string[];
  /** Só entra no menu com o envio ao PDV ligado — ver `enviar_ao_pdv`. */
  soComEnvioAoPdv?: boolean;
  /** 🔑 Só entra com MAIS DE UMA loja. Com uma só, a visão da rede é o
      Início repetido — e item de menu que leva a uma tela redundante ensina
      a ignorar o menu. */
  soComVariasLojas?: boolean;
  /** 🔑 Só entra com o módulo de Reservas ligado NESTA loja
      (`parametros.reservas_ligado`). Casa que não faz reserva não tem por que
      ver um grupo inteiro que não leva a lugar nenhum. */
  soComReservas?: boolean;
  /** 🔑 Um nível a mais dentro do grupo (24/09/2026: "Reservas" com Agenda e
      Salão dentro do Portal de Clientes). Itens com o mesmo `subgrupo` aparecem
      sob um título recolhível; a busca continua vendo cada item. */
  subgrupo?: string;
  /** ⚠️ O subgrupo fica mesmo com UM item só — exceção à regra de
      `blocosDoGrupo`. Pedido do dono (14/10/2026): "Catálogos › Cadastro" no
      Portal de Clientes, que deve ganhar telas irmãs. */
  manterSubgrupo?: boolean;
  /** 🔑 180: só o programador vê (a Liberação de telas). Não é chave de papel, e a tela nunca
      se desliga — senão ninguém conseguiria religar nada. */
  soProgramador?: boolean;
  /** 🔑 180: tela que abre com QUALQUER chave de outros módulos (Relatórios). Na liberação, ela não
      segura as chaves das outras telas ligadas — só as que são só dela. */
  hub?: boolean;
};

export type GrupoMenu = { grupo: string; icone: NomeIcone; itens: ItemMenu[] };

export const MENU: GrupoMenu[] = [
  // 🔑 **A ORDEM é a do dono** (28/09/2026): Cadastro · Nota de entrada · Vendas ·
  // Estoque · CMV · Portal de Clientes · Etiquetas · Administração — o caminho do dado,
  // da compra ao número.
  {
    grupo: "Cadastros",
    icone: "etiqueta",
    itens: [
      { href: "/produtos", nome: "Produtos", icone: "caixa", chave: "cadastros.produtos" },
      { href: "/fichas", nome: "Fichas técnicas", icone: "ficha", chave: "fichas.visualizar" },
      // 🔑 **"Pessoas", e não "Fornecedores"** (04/09/2026, pedido do dono): a
      // tabela passou a guardar quem não vende nada para a casa —
      // funcionário, sócio. ⚠️ A ROTA continua `/fornecedores`: mudá-la
      // espalharia risco por Compras, Integrações e exportações para o
      // usuário ver exatamente a mesma tela. O nome que importa é o do menu.
      { href: "/fornecedores", nome: "Pessoas", icone: "pessoa", chave: "cadastros.fornecedores" },
      // As quatro num item só. Quem procura "local de estoque" no menu não o
      // encontra pelo nome — por isso a tela DIZ o que tem dentro, logo abaixo
      // do título, e cada aba tem endereço próprio (`?aba=locais`).
      {
        href: "/cadastros",
        nome: "Tabelas de apoio",
        icone: "tabelas",
        chave: ["cadastros.setores", "cadastros.locais", "cadastros.categorias",
                "cadastros.unidades_medida", "cmv.grupos"],
      },
    ],
  },
  {
    grupo: "Compras",
    icone: "nota",
    itens: [
      // 🔑 Painel de compras (10/12/2026): começa pelas variações de preço de compra.
      { href: "/compras/painel", nome: "Painel", icone: "grafico", chave: ["compras.notas", "cmv.relatorios"] },
      { href: "/compras", nome: "Notas de entrada", icone: "nota", chave: "compras.notas" },
      // 🔑 Recebimento de notas (162, 24/11/2026): quem recebeu, e se a nota chegou ao sistema.
      { href: "/compras/recebimentos", nome: "Recebimento de notas", icone: "nota",
        chave: ["compras.receber", "compras.notas"] },
      {
        href: "/compras/ordens",
        nome: "Ordem de compra",
        icone: "nota",
        chave: ["compras.ordem_solicitar", "compras.ordem_comprar"],
      },
    ],
  },
  {
    grupo: "Vendas",
    icone: "vendas",
    itens: [
      // 🔑 Contas a receber saiu daqui para o grupo Financeiro (163, 24/11/2026).
      // 🔑 O estudo das vendas (21/10/2026) — a mesma chave dos documentos.
      { href: "/vendas/painel", nome: "Painel", icone: "grafico",
        chave: ["cmv.painel", "cmv.relatorios"] },
      // 🔑 (16/12/2026, 1.4.02) Cada produto entre períodos, mês a mês, curva ABC e a evolução de um produto.
      { href: "/vendas/analise-produtos", nome: "Análise por produto", icone: "grafico",
        chave: ["cmv.painel", "cmv.relatorios"] },
      // Os documentos de venda (cupons do PDV e os lançados à mão) — a antiga "Vendas".
      { href: "/vendas", nome: "Documentos", icone: "vendas", chave: "cmv.painel" },
      // 🔑 05/12/2026: por que o total do Botané difere do PDV, dia a dia, com o motivo.
      { href: "/vendas/conferencia-pdv", nome: "Conferência com o PDV", icone: "calendario",
        chave: "cmv.painel" },
      // 🔑 A conferência do caixa (161, 24/11/2026): esperado na gaveta × contado, por dia.
      { href: "/vendas/caixa", nome: "Caixa", icone: "calendario", chave: "vendas.caixa" },
    ],
  },
  {
    grupo: "Estoque",
    icone: "caixas",
    itens: [
      // 🔑 A visão para decidir (22/10/2026) — a mesma chave de Saldos: não mostra nada que
      // a lista e o razão já não mostrem.
      { href: "/estoque/painel", nome: "Painel", icone: "grafico", chave: "estoque.saldos" },
      { href: "/estoque", nome: "Saldos e movimentos", icone: "caixas", chave: "estoque.saldos" },
      {
        href: "/ajustes",
        nome: "Ajustes",
        icone: "ajustes",
        // ⚠️ Lista de chaves: a tela serve a vários tipos, e quem tem só a de
        // custo (ou só a de perda) também precisa chegar nela.
        chave: ["estoque.entradas", "estoque.saidas", "estoque.perdas",
                "estoque.custo"],
      },
      // 🔑 (04/12/2026, pedido do dono) Estoque ▸ Transferência: Cadastro, Solicitação e Remessa num subgrupo.
      // ⚠️ `manterSubgrupo`: numa casa só sobra o Cadastro, e ele continua dentro de "Transferência".
      { href: "/estoque/transferencias", nome: "Cadastro", icone: "caminhao", chave: "estoque.transferencias",
        subgrupo: "Transferência", manterSubgrupo: true },
      // (178) A filial pede à matriz; a matriz monta a remessa. Só com mais de uma loja.
      {
        href: "/estoque/solicitacoes",
        nome: "Solicitação",
        icone: "loja",
        soComVariasLojas: true,
        chave: ["estoque.solicitar", "estoque.transferencias", "estoque.transferencia_receber"],
        subgrupo: "Transferência",
      },
      // 209 (11/12/2026, pedido do dono): "Remessa" saiu do menu — virou a aba Remessas da Solicitação.
      { href: "/producao", nome: "Produção", icone: "panela",
        chave: ["producao.registrar", "producao.agenda"] },
      { href: "/inventario", nome: "Inventário", icone: "inventario", chave: "estoque.inventario" },
      // 🔑 Gôndolas (176): o planograma, a reposição do dia e a conferência. (04/12/2026, pedido do dono)
      // num subgrupo "Gôndola": Cadastro, Reposição e Conferência.
      { href: "/gondolas", nome: "Cadastro", icone: "config", chave: "gondolas.configurar",
        subgrupo: "Gôndola", manterSubgrupo: true },
      { href: "/gondolas/reposicao", nome: "Reposição", icone: "caixa", chave: "gondolas.repor",
        subgrupo: "Gôndola", manterSubgrupo: true },
      { href: "/gondolas/conferir", nome: "Conferência", icone: "inventario", chave: "gondolas.conferir",
        subgrupo: "Gôndola", manterSubgrupo: true },
      // 🔑 **Patrimônio** (139, pedido do dono, 27/10/2026): os bens, a plaqueta e a manutenção.
      // ⚠️ Mora em Estoque por ser "o que a casa tem", mas não mexe no razão.
      {
        href: "/patrimonio",
        nome: "Patrimônio",
        icone: "ferramenta",
        chave: ["patrimonio.ver", "patrimonio.cadastrar", "patrimonio.manutencao"],
      },
    ],
  },
  {
    // 🔑 **CMV direto no menu** (pedido do dono, 28/09/2026: *"colocar o CMV diretamente no
    // menu; criar um novo item com Vendas, e dentro Períodos e Documentos (atual Vendas)"*).
    // Grupo de um item só vira item em `montarMenu` — é o que o põe direto na lateral.
    // ⚠️ Por isso a Visão da rede saiu daqui (foi para Administração): com ela, numa casa de
    // duas lojas, o CMV voltaria a ser uma pasta com dois itens.
    grupo: "CMV",
    icone: "grafico",
    itens: [
      { href: "/cmv", nome: "CMV", icone: "grafico", chave: "cmv.painel" },
    ],
  },
  {
    // 🔑 **Módulo Financeiro** (163, pedido do dono de 24/11/2026): o que a casa recebe e o que
    // paga. Contas a receber veio de Vendas, sem mudar de endereço.
    grupo: "Financeiro",
    icone: "preco",
    itens: [
      // 🔑 Etapa 2 (25/11/2026): o que vence pela frente e o mês, pago × em aberto.
      { href: "/financeiro/painel", nome: "Painel", icone: "grafico",
        chave: ["financeiro.pagar_ver", "financeiro.pagar_lancar", "financeiro.pagar_baixar"] },
      // 🔑 Etapa 4 (25/11/2026): entradas × saídas dia a dia, com o saldo acumulado.
      { href: "/financeiro/fluxo", nome: "Fluxo de caixa", icone: "grafico",
        chave: ["financeiro.pagar_ver", "financeiro.pagar_lancar", "financeiro.pagar_baixar"] },
      // ⚠️ **Não entra com `cmv.painel`.** Esta tela mostra o que cada PESSOA deve — dívida
      // individual, não número de negócio — e a chave do painel é a mais larga da casa.
      // 🔑 217 (14/12/2026, etapa 2 dos pedidos): o contas a receber GERAL — pedidos por parcela e lançados à mão.
      { href: "/financeiro/receber", nome: "Contas a receber", icone: "calendario",
        chave: ["financeiro.receber_ver", "financeiro.receber_baixar"] },
      // O antigo "Contas a receber" é o CONSUMO DA EQUIPE (lotes por pessoa): ganhou o nome do que é quando nasceu o
      // geral, ao lado. O endereço não mudou.
      {
        href: "/receber",
        nome: "Consumo da equipe",
        icone: "calendario",
        chave: ["consumo.periodos", "cmv.relatorios"],
      },
      { href: "/financeiro/pagar", nome: "Contas a pagar", icone: "nota",
        chave: ["financeiro.pagar_ver", "financeiro.pagar_lancar", "financeiro.pagar_baixar"] },
    ],
  },
  {
    // 🔑 **Precificação** (05/10/2026, `docs/precificacao-estudo.md`; o grupo se chamou
    // "Preços" por um dia — o dono pediu o nome do módulo). Três telas: a que analisa e
    // aplica, a evolução de preço × custo e a configuração da loja.
    // ⚠️ Fora do grupo do CMV de propósito: o dono pediu o CMV direto no menu, e um segundo
    // item ali o transformaria de volta numa pasta.
    // ⚠️ "Preço × custo" continua aceitando as chaves do CMV: a tela nasceu com elas, e quem
    // a usava não pode perdê-la no deploy.
    grupo: "Precificação",
    icone: "preco",
    itens: [
      { href: "/precificacao", nome: "Precificação", icone: "preco", chave: "precificacao.analisar" },
      {
        href: "/precos", nome: "Preço × custo", icone: "grafico",
        chave: ["precificacao.analisar", "cmv.painel", "cmv.relatorios"],
      },
      {
        href: "/precificacao/configuracao", nome: "Configuração", icone: "config",
        chave: ["precificacao.configurar", "precificacao.analisar"],
      },
    ],
  },
  {
    // 🔑 **"Portal de Clientes"** (pedido do dono, 24/09/2026: *"alterar o
    // módulo Reservas para Portal de Clientes. No menu: Portal de Clientes —
    // Configuração — Reservas, e dentro dois submenus, Agenda e Salão; no mesmo
    // nível de Reservas, Catálogos."*). O módulo cresceu além da mesa: é tudo o
    // que o cliente vê no site — reserva, cardápios, cadastro e contato.
    // ⚠️ **O grupo inteiro só existe com o módulo ligado** nesta loja (migração
    // 068). O `soComReservas` vai em CADA item, não no grupo: o filtro do menu é
    // por item, e grupo que fica sem item some sozinho.
    // ⚠️ As chaves (`reservas.*`, `catalogos.*`) e as rotas (`/reservas/...`)
    // NÃO mudaram de nome: renomear chave de permissão reescreveria papéis, e
    // rota nova quebraria atalho e favorito de quem já usa.
    grupo: "Portal de Clientes",
    icone: "pessoa",
    itens: [
      // 🔑 **A ordem do Portal** (pedido do dono, 14/10/2026): Clientes, QR codes,
      // Reservas (Agenda, Salão, Configuração), Fidelidade (Painel, Códigos, Prêmios,
      // Configuração), Catálogos (Cadastro) e Pedidos (Painel, Lista de pedidos).
      // A Configuração que era solta é a da reserva e foi para dentro de Reservas.
      {
        // 🔑 **Clientes** (pedido do dono, 24/09/2026: *"dentro do Portal do
        // Cliente, criar o menu e a página para listar os clientes
        // cadastrados"*). Mesmo nível de Reservas e Catálogos: o cadastro serve
        // aos dois. `reservas.ver` basta — a agenda já mostra nome e telefone.
        href: "/reservas/clientes",
        nome: "Clientes",
        icone: "usuarios",
        chave: "reservas.ver",
        soComReservas: true,
      },
      {
        // 🔑 **Painel de clientes** (pedido do dono, 04/11/2026): o painel "Leads" do
        // LeadsFood — base, novos por mês e dia, idade × gênero, cidades e origem.
        href: "/reservas/clientes/painel",
        nome: "Painel de clientes",
        icone: "grafico",
        chave: "reservas.ver",
        soComReservas: true,
      },
      {
        // 🔑 **QR codes** (pedido do dono, 27/09/2026): site, reserva, cardápio de mesa e
        // fidelidade — todos os QR da casa num lugar só, com a impressão.
        href: "/reservas/qrcodes",
        nome: "QR codes",
        icone: "etiqueta",
        chave: "reservas.configurar",
        soComReservas: true,
      },
      {
        // 🔑 **App de reservas** (187, pedido do dono, 05/12/2026: *"faz o app de reserva configurável pelo cliente
        // por dentro do sistema"*): os textos e o que aparece no início do site, loja por loja.
        href: "/reservas/app",
        // 05/12/2026 (dono): "mudo o nome no menu para App".
        nome: "App",
        icone: "config",
        chave: "reservas.configurar",
        soComReservas: true,
      },
      {
        // 🔑 A agenda vem PRIMEIRO dentro de Reservas: é a tela que a recepção
        // abre todo dia. O salão se monta no começo e quase nunca mais.
        href: "/reservas/agenda",
        nome: "Agenda",
        icone: "agenda",
        chave: ["reservas.ver", "reservas.editar"],
        soComReservas: true,
        subgrupo: "Reservas",
      },
      {
        // 🔑 **Painel** (pedido do dono, 30/10/2026: os gráficos do BI de reservas do
        // LeadsFood): dia da semana, mês, objetivo, horário e grupos grandes.
        href: "/reservas/painel",
        nome: "Painel",
        icone: "grafico",
        chave: "reservas.ver",
        soComReservas: true,
        subgrupo: "Reservas",
      },
      {
        // 🔑 **Plano de ação** (pedido do dono, 30/10/2026: *"comece pelo plano de ação de
        // reservas"*, a tela do LeadsFood): quem chamar de volta, com o WhatsApp pronto.
        href: "/reservas/plano-de-acao",
        nome: "Plano de ação",
        icone: "grafico",
        chave: "reservas.ver",
        soComReservas: true,
        subgrupo: "Reservas",
      },
      {
        href: "/reservas/salao",
        nome: "Salão",
        icone: "mesas",
        // ⚠️ `reservas.ver` basta para OLHAR o salão — quem atende o telefone
        // precisa saber quantos lugares existem. Editar exige `configurar`, e
        // quem decide é o servidor; a tela só esconde os controles.
        chave: ["reservas.ver", "reservas.configurar"],
        soComReservas: true,
        subgrupo: "Reservas",
      },
      {
        href: "/reservas/configuracoes",
        nome: "Configuração",
        icone: "config",
        chave: "reservas.configurar",
        soComReservas: true,
        subgrupo: "Reservas",
      },
      {
        // 🔑 **Painel** (pedido do dono, 27/09/2026: *"visualizar tudo que diz respeito ao
        // plano de fidelidade em uma só tela"*). Primeiro do subgrupo: é a visão geral.
        href: "/fidelidade/painel",
        nome: "Painel",
        icone: "presente",
        chave: "fidelidade.operar",
        soComReservas: true,
        subgrupo: "Fidelidade",
      },
      {
        // 🔑 **Códigos** (pedido do dono, 27/09/2026): a tela do caixa no método
        // "código de confirmação" — o cliente lê o QR do caixa e o código aparece aqui.
        href: "/fidelidade/codigos",
        nome: "Códigos",
        icone: "chave",
        chave: "fidelidade.operar",
        soComReservas: true,
        subgrupo: "Fidelidade",
      },
      {
        // 🔑 **Fidelidade** (pedido do dono, 24/09/2026: *"no menu podemos ter um
        // Fidelidade — Configuração"*). O cartão de visitas com check-in por QR.
        href: "/fidelidade/premios",
        nome: "Prêmios",
        icone: "etiqueta",
        chave: "fidelidade.operar",
        soComReservas: true,
        subgrupo: "Fidelidade",
      },
      {
        href: "/fidelidade/configuracao",
        nome: "Configuração",
        icone: "config",
        chave: "fidelidade.configurar",
        soComReservas: true,
        subgrupo: "Fidelidade",
      },
      {
        // 🔑 **Vales** (pedido do dono, 01/12/2026: *"em Portal de Clientes, vamos criar o
        // Menu Vales. Dentro dele, Cadastro"*). A baixa entra aqui depois.
        href: "/vales",
        nome: "Cadastro",
        icone: "presente",
        chave: ["vales.ver", "vales.editar"],
        soComReservas: true,
        subgrupo: "Vales",
      },
      {
        // 171: o pedido, o pagamento confirmado (só então nasce o código) e a impressão.
        href: "/vales/emissao",
        nome: "Emissão",
        icone: "etiqueta",
        chave: ["vales.emitir", "vales.confirmar"],
        soComReservas: true,
        subgrupo: "Vales",
      },
      {
        // 173: o uso no caixa — o cliente apresenta o código; saldo, baixa com o cupom e histórico.
        href: "/vales/uso",
        nome: "Usar vale",
        icone: "caixa",
        chave: ["vales.baixar", "vales.estornar", "vales.prorrogar"],
        soComReservas: true,
        subgrupo: "Vales",
      },
      {
        // 173: a venda pelo site (liga/desliga e a chave Pix). Só quem tem `vales.site`.
        href: "/vales/site",
        nome: "Venda pelo site",
        icone: "config",
        chave: "vales.site",
        soComReservas: true,
        subgrupo: "Vales",
      },
      {
        // 🔑 Catálogos no MESMO nível de Reservas (pedido do dono): é o que o
        // site apresenta, não uma parte da agenda.
        href: "/catalogos",
        nome: "Cadastro",
        icone: "vendas",
        // ⚠️ `ver` basta para OLHAR; criar é que exige `editar`, e quem decide
        // é o servidor — a tela só esconde os controles.
        chave: ["catalogos.ver", "catalogos.editar"],
        soComReservas: true,
        subgrupo: "Catálogos",
        manterSubgrupo: true,
      },
      {
        // 🔑 **Cardápio Vivo** (pedido do dono, 14/10/2026): o cardápio da mesa como feed.
        // A configuração da loja e o acesso das mesas (QR e NFC).
        href: "/cardapio-vivo",
        nome: "Cardápio Vivo",
        icone: "mesas",
        chave: ["catalogos.ver", "catalogos.editar"],
        soComReservas: true,
        subgrupo: "Catálogos",
      },
      {
        // 🔑 **Anúncios** (121, pedido do dono, 16/10/2026): da casa ou de outra marca, no meio do
        // Cardápio Vivo, com o ritmo da casa e o relatório para apresentar ao parceiro.
        href: "/cardapio-vivo/anuncios",
        nome: "Anúncios",
        icone: "grafico",
        chave: ["catalogos.ver", "catalogos.editar"],
        soComReservas: true,
        subgrupo: "Catálogos",
      },
      {
        // 🔑 **Atenção × Vendas** (fase 2, 115): a atenção do feed cruzada com venda e margem.
        href: "/cardapio-vivo/atencao",
        nome: "Atenção × Vendas",
        icone: "grafico",
        chave: "cardapio.atencao",
        soComReservas: true,
        subgrupo: "Catálogos",
      },
      {
        // 🔑 **Testes A/B** (fase 3, 116): vídeo × foto e ordem atual × sugerida.
        href: "/cardapio-vivo/testes",
        nome: "Testes A/B",
        icone: "grafico",
        chave: "cardapio.atencao",
        soComReservas: true,
        subgrupo: "Catálogos",
      },
    ],
  },
  {
    // 🔑 **Pedidos, um grupo próprio** (pedido do dono, 14/12/2026: *"retirar o Pedidos de dentro do portal de
    // cliente e colocar o orçamentos como primeira opção"*). Saiu do Portal de Clientes porque já não é só o site:
    // tem o orçamento, o pedido digitado e, adiante, a OS. ⚠️ Continua `soComReservas`: as rotas de pedidos exigem o
    // Portal ligado na loja (a mesma trava de antes) — sem ele, o grupo some em vez de abrir tela com erro.
    grupo: "Pedidos",
    icone: "nota",
    itens: [
      {
        // 215: a proposta antes do pedido — versões, PDF, aprovado vira pedido.
        href: "/pedidos/orcamentos",
        nome: "Orçamentos",
        icone: "ficha",
        chave: "pedidos.orcamentos",
        soComReservas: true,
      },
      {
        // O painel: é a tela que o balcão deixa aberta (28/09/2026).
        href: "/pedidos/painel",
        nome: "Painel",
        icone: "grafico",
        chave: ["pedidos.ver", "pedidos.operar"],
        soComReservas: true,
      },
      {
        href: "/pedidos",
        nome: "Lista de pedidos",
        icone: "nota",
        chave: ["pedidos.ver", "pedidos.operar"],
        soComReservas: true,
      },
      {
        // 🔑 218 (etapa 3): as ordens de serviço — cronograma por calendário e por produto, checklist e impressão.
        href: "/pedidos/producao",
        nome: "Produção (OS)",
        icone: "ficha",
        chave: ["pedidos.producao", "pedidos.operar"],
        soComReservas: true,
      },
      {
        // 🔑 220 (decisão do dono, 14/12/2026): o pago num pedido cancelado vira crédito no próximo pedido.
        href: "/pedidos/creditos",
        nome: "Créditos de clientes",
        icone: "nota",
        chave: ["pedidos.ver", "pedidos.operar"],
        soComReservas: true,
      },
      {
        // 🔑 221 (regra da casa, 15/12/2026): acima de 50 unidades, 10% na quantidade inteira (16/12); bebidas e entregas fora.
        href: "/pedidos/desconto-quantidade",
        nome: "Desconto por quantidade",
        icone: "config",
        chave: ["pedidos.regras", "pedidos.orcamentos"],
        soComReservas: true,
      },
    ],
  },
  {
    // 🔑 **Etiquetas** (pedido do dono, 28/09/2026: *"um novo módulo, o de Etiquetas,
    // para controlar validade, quantidade e demais coisas úteis, em produtos produzidos
    // e abertos para consumo"*). Imprimir primeiro: é o gesto da bancada, várias vezes
    // por dia; o painel é a checagem da manhã.
    grupo: "Etiquetas",
    icone: "etiqueta",
    itens: [
      { href: "/etiquetas", nome: "Imprimir", icone: "etiqueta", chave: "etiquetas.imprimir" },
      { href: "/etiquetas/painel", nome: "Painel de validades", icone: "calendario",
        chave: "etiquetas.imprimir" },
      { href: "/etiquetas/configuracao", nome: "Configuração", icone: "config",
        chave: "etiquetas.configurar" },
    ],
  },
  {
    // 🔑 **Rede** (04/12/2026, pedido do dono): com mais de uma loja, o gestor vê a rede inteira — a Visão da rede (o
    // CMV de cada loja, que morava em Administração), o estoque por loja e as vendas por loja.
    grupo: "Rede",
    icone: "rede",
    itens: [
      { href: "/rede", nome: "Visão geral", icone: "rede", chave: "cmv.painel", soComVariasLojas: true },
      { href: "/rede/estoque", nome: "Estoque", icone: "caixas", chave: "estoque.saldos", soComVariasLojas: true },
      { href: "/rede/vendas", nome: "Vendas", icone: "vendas", chave: ["cmv.painel", "cmv.relatorios"],
        soComVariasLojas: true },
    ],
  },
  {
    // 🔑 **Análise** (layout novo, fases 3 e 4 — 05/11/2026, pedido do dono): a tela única de
    // Relatórios (os padrão do catálogo e os personalizados) e o Estúdio BI, que só o
    // administrador usa. ⚠️ Relatórios abre para quem tem QUALQUER relatório: a própria tela
    // mostra só os que a pessoa pode tirar (o catálogo do servidor já vem filtrado).
    grupo: "Análise",
    icone: "grafico",
    itens: [
      { href: "/relatorios", nome: "Relatórios", icone: "exportar", hub: true,
        chave: ["estoque.saldos", "cmv.painel", "cmv.relatorios", "compras.notas", "reservas.ver",
                "fichas.visualizar", "cadastros.produtos", "producao.agenda", "etiquetas.imprimir",
                "pedidos.ver", "fidelidade.operar", "patrimonio.ver", "admin.auditoria",
                "relatorios.personalizados", "bi.estudio"] },
      { href: "/bi", nome: "Estúdio BI", icone: "grafico", chave: "bi.estudio" },
    ],
  },
  {
    // 🔑 225 (15/12/2026, pedido do dono): a ponte entre o Botané e o PDV — o espelho SÓ LEITURA dos cadastros de lá
    // (categorias, cadastros do produto, preço e impostos, financeiro, operação) e, quando ligada, a exportação.
    grupo: "PDV",
    icone: "tomada",
    itens: [
      { href: "/pdv", nome: "Ponte com o PDV", icone: "tomada",
        chave: ["pdv.consultar", "integracao.pdv", "admin.integracoes"] },
      { href: "/pdv?aba=categorias", nome: "Categorias do PDV", icone: "tabelas",
        chave: ["pdv.consultar", "integracao.pdv", "cadastros.categorias"] },
      { href: "/pdv?aba=perfis", nome: "Grupos tributários", icone: "tabelas",
        chave: ["pdv.consultar", "integracao.pdv"] },
      { href: "/pdv?aba=preparo", nome: "Preparo do envio", icone: "ajustes",
        chave: ["pdv.consultar", "integracao.pdv"] },
      { href: "/pdv?aba=modificadores", nome: "Modificadores do PDV", icone: "tabelas",
        chave: ["pdv.consultar", "integracao.pdv"] },
      // ⚠️ Só aparece com o envio ao PDV LIGADO. Item de menu para um recurso
      // desligado é uma porta que abre numa tela que explica que não faz nada.
      {
        href: "/exportacao",
        nome: "Exportação para o PDV",
        icone: "exportar",
        chave: ["integracao.pdv", "admin.integracoes"],
        soComEnvioAoPdv: true,
      },
    ],
  },
  {
    grupo: "Administração",
    icone: "predio",
    itens: [
      { href: "/empresa", nome: "Empresa", icone: "predio", chave: "admin.empresa" },
      { href: "/lojas", nome: "Lojas", icone: "loja", chave: "admin.unidades" },
      { href: "/usuarios", nome: "Usuários", icone: "usuarios", chave: "admin.usuarios" },
      { href: "/papeis", nome: "Papéis e permissões", icone: "chave", chave: "admin.papeis" },
      { href: "/integracoes", nome: "Integrações", icone: "tomada", chave: "admin.integracoes" },
      // 🔑 (04/12/2026, pedido do dono) Tudo do WhatsApp num lugar: escolhe a loja, configura e vê os envios.
      { href: "/notificacoes", nome: "Notificações", icone: "conversa", chave: ["admin.unidades", "admin.integracoes"] },
      { href: "/auditoria", nome: "Auditoria", icone: "lupa", chave: "admin.auditoria" },
      // 🔑 223 (15/12/2026, pedido do dono): pedidos de ajuste, erro e processo novo, com fotos e conversa — "sem que
      // as conversas fiquem perdidas no whatsapp". O Claude lê e responde pelo conector.
      { href: "/melhorias", nome: "Melhorias", icone: "ferramenta", chave: ["melhorias.abrir", "melhorias.gerir"] },
      // 🔑 180 (03/12/2026): o menu inteiro, para o programador liberar o que a casa comprou.
      { href: "/liberacao", nome: "Liberação de telas", icone: "chave", soProgramador: true },
    ],
  },
];

/**
 * O Início não pertence a grupo nenhum.
 *
 * 🔑 **Um grupo de um item só é uma pasta com um papel dentro.** "Operação"
 * existia para abrigar Início, Alertas e Ajuda — e as duas últimas foram para o
 * menu do usuário, onde a pessoa as procura: alerta e manual são de QUEM está
 * usando, não de um assunto do sistema. Sobrou o Início, e um cabeçalho de
 * grupo sobre ele só custava um clique para chegar à primeira tela.
 */
export const INICIO: ItemMenu = { href: "/", nome: "Início", icone: "casa" };

/**
 * 🔑 **As seções do menu** (layout novo — protótipo aprovado em 05/11/2026: OPERAÇÃO, GESTÃO,
 * ANÁLISE, SISTEMA). ⚠️ A ORDEM dos grupos continua a do dono (28/09/2026, conferida pela
 * bateria): as seções só dão título a trechos seguidos dela.
 */
export const SECAO_DO_GRUPO: Record<string, string> = {
  Cadastros: "Operação", Compras: "Operação", Vendas: "Operação", Estoque: "Operação",
  CMV: "Gestão", Financeiro: "Gestão", "Precificação": "Gestão", "Portal de Clientes": "Gestão", Pedidos: "Gestão", Etiquetas: "Gestão",
  Rede: "Gestão",
  "Análise": "Análise",
  PDV: "Sistema",
  "Administração": "Sistema",
};
/** Grupo cujos itens vão SOLTOS sob o título da seção (o protótipo: Relatórios e Estúdio BI). */
export const GRUPOS_SOLTOS = new Set(["Análise"]);

export type Ambiente = {
  pode: (chave: string) => boolean;
  /** Dica de interface: item de menu para recurso desligado é porta que não leva a nada. */
  enviaAoPdv: boolean;
  /** A casa tem mais de uma loja que esta pessoa enxerga. */
  variasLojas: boolean;
  temReservas: boolean;
  /** 180: o programador vê a Liberação de telas. */
  programador?: boolean;
  /** 180: as telas que esta instalação não liberou. */
  desligadas?: ReadonlySet<string>;
};

/** Uma entrada do menu já montado: ou um item solto, ou um grupo com filhos. */
export type Entrada =
  | { tipo: "item"; grupo: string; item: ItemMenu }
  | { tipo: "grupo"; grupo: string; icone: NomeIcone; itens: ItemMenu[] };

const visivel = (i: ItemMenu, a: Ambiente) =>
  (!i.chave || (Array.isArray(i.chave) ? i.chave.some(a.pode) : a.pode(i.chave))) &&
  (!i.soComEnvioAoPdv || a.enviaAoPdv) &&
  (!i.soComVariasLojas || a.variasLojas) &&
  (!i.soComReservas || a.temReservas) &&
  (!i.soProgramador || !!a.programador) &&
  !a.desligadas?.has(i.href);

/**
 * 🔑 180: as chaves que ficariam SEM NENHUMA tela ligada se `desligadas` fossem desligadas —
 * são essas que o servidor tira de todo mundo. Chave que ainda serve a uma tela ligada fica.
 *
 * ⚠️ **Chave que não abre tela nenhuma acompanha o MÓDULO** (o prefixo antes do ponto):
 * `patrimonio.conferir` vive dentro da tela de Patrimônio e não está no menu — sem esta regra,
 * desligar o Patrimônio deixava a rota aberta por ela. Sai quando todas as chaves de tela do
 * mesmo módulo saem; módulo sem nenhuma tela (ex.: uma chave técnica) fica sempre.
 */
export function chavesSemTela(desligadas: ReadonlySet<string>, todasAsChaves: string[] = []): string[] {
  const ligadas = new Set<string>();
  const doMenu = new Set<string>();
  const chavesDe = (i: ItemMenu) => (!i.chave ? [] : Array.isArray(i.chave) ? i.chave : [i.chave]);
  const itens = MENU.flatMap((g) => g.itens);
  // ⚠️ O hub (Relatórios) só segura as chaves que nenhuma outra tela usa: senão o "patrimonio.ver"
  // da lista dele manteria o Patrimônio aberto com a tela do Patrimônio desligada.
  const deTela = new Set(itens.filter((i) => !i.hub).flatMap(chavesDe));
  for (const i of itens) {
    for (const c of chavesDe(i)) {
      doMenu.add(c);
      if (!desligadas.has(i.href) && (!i.hub || !deTela.has(c))) ligadas.add(c);
    }
  }
  const modulo = (c: string) => c.split(".")[0];
  const modulosDoMenu = new Set([...doMenu].map(modulo));
  const modulosLigados = new Set([...ligadas].map(modulo));
  const sai = new Set([...doMenu].filter((c) => !ligadas.has(c)));
  for (const c of todasAsChaves) {
    if (!doMenu.has(c) && modulosDoMenu.has(modulo(c)) && !modulosLigados.has(modulo(c))) sai.add(c);
  }
  return [...sai].sort();
}

/**
 * O menu desta pessoa, nesta loja.
 *
 * 🔑 **Grupo que sobra com UM item vira item.** Abrir uma pasta com um papel
 * dentro é um clique que não compra nada — e isso não vale só para o CMV, que
 * nasce com um item: vale para quem tem permissão de uma tela só dentro de um
 * grupo de seis. Antes, essa pessoa clicava em "ADMINISTRAÇÃO" para encontrar
 * "Usuários" sozinho lá dentro.
 */
export function montarMenu(a: Ambiente): Entrada[] {
  const entradas: Entrada[] = [];
  for (const g of MENU) {
    const itens = g.itens.filter((i) => visivel(i, a));
    if (!itens.length) continue;
    if (itens.length === 1) entradas.push({ tipo: "item", grupo: g.grupo, item: itens[0] });
    else entradas.push({ tipo: "grupo", grupo: g.grupo, icone: g.icone, itens });
  }
  return entradas;
}

/** Tudo o que esta pessoa pode abrir, numa lista só — é o que a busca varre. */
export function telasDisponiveis(a: Ambiente): (ItemMenu & { grupo: string })[] {
  return [
    { ...INICIO, grupo: "Início" },
    ...MENU.flatMap((g) => g.itens.filter((i) => visivel(i, a)).map((i) => ({ ...i, grupo: g.grupo }))),
  ];
}

/** Um pedaço do grupo já aberto: um item solto, ou um subgrupo com os seus. */
export type Bloco =
  | { tipo: "item"; item: ItemMenu }
  | { tipo: "sub"; nome: string; icone: NomeIcone; itens: ItemMenu[] };

/**
 * Os itens de um grupo, com os de mesmo `subgrupo` juntos.
 *
 * ⚠️ **Subgrupo que sobra com UM item vira item** — a mesma regra do grupo em
 * `montarMenu`: um título para abrir e achar uma tela só é um clique à toa.
 */
export function blocosDoGrupo(itens: ItemMenu[]): Bloco[] {
  const blocos: Bloco[] = [];
  for (const i of itens) {
    if (!i.subgrupo) {
      blocos.push({ tipo: "item", item: i });
      continue;
    }
    const ja = blocos.find((b) => b.tipo === "sub" && b.nome === i.subgrupo);
    if (ja && ja.tipo === "sub") ja.itens.push(i);
    else blocos.push({ tipo: "sub", nome: i.subgrupo, icone: i.icone, itens: [i] });
  }
  return blocos.map((b) => (b.tipo === "sub" && b.itens.length === 1 && !b.itens[0].manterSubgrupo
    ? { tipo: "item", item: b.itens[0] } : b));
}
