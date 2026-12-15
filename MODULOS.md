# Os módulos do Botané

> O sistema pensado por área de negócio, e não por camada. Serve para responder
> três perguntas que apareciam toda vez: **o que eu leio antes de mexer aqui**,
> **o que eu rodo depois** e **onde isto mora**.

⚠️ **Os módulos são organização, não pastas.** O código continua onde sempre
esteve — `api/routers/`, `api/services/`, `web/app/(app)/`. Mover arquivo para
pasta de módulo mexeria em dezenas de imports e na ordem de declaração de rota
(que já custou um bug neste projeto) sem entregar nada que este documento não
entregue.

🔑 **A memória segue os módulos**, um arquivo por módulo em
[`docs/memoria/`](docs/memoria/). Antes de mexer num módulo, leia o arquivo dele
— é lá que estão os "já tentei assim e quebrou".

| Módulo | Memória | Suítes |
|---|---|---|
| [Cadastros](#cadastros) | `docs/memoria/cadastros.md` | `cadastros`, `pessoas`, `produto_do_omie`, `vinculo`, `conversao`, `acucar_500g`, `utensilios`, `troca_de_unidade`, `openfoodfacts`, `kits`, `descricoes`, `produtos_pdv` |
| [Produção](#produção) | `docs/memoria/producao.md` | `fichas`, `fila_e_rascunhos`, `relatorio_fichas`, `producao`, `rendimento`, `rendimento_por_local`, `setor_que_produz`, `operacional`, `tarefas` |
| [Compras](#compras) | `docs/memoria/compras.md` | `notas`, `notas_lote`, `ean_das_notas`, `ordens_compra` |
| [Custos](#custos) | `docs/memoria/custos.md` | `memoria`, `lotes`, `preco_custo`, `custo_referencia` |
| [Estoque](#estoque) | `docs/memoria/estoque.md` | `estoque`, `ajustes`, `reprocessar`, `inventario_filtros`, `contagem_parcelas`, `transferencias`, `duas_lojas`, `alertas`, `lotes` |
| [Vendas](#vendas) | `docs/memoria/vendas.md` | `vendas`, `venda_consumo_interno`, `venda_motivo`, `vendas_motivos`, `consumo_pessoa`, `receber`, `pdv_legal`, `rotulos_cabem` |
| [Administrativo](#administrativo) | `docs/memoria/administrativo.md` | `fundacao`, `sessao`, `senha`, `bloqueio_login`, `tokens_api`, `conector_claude`, `lojas_do_usuario`, `setor_do_usuario`, `assistente_whatsapp`, `assistente_conversa`, `assistente_audio`, `assistente_lancar`, `assistente_bomdia`, `assistente_equipe`, `melhorias`, `omie`, `agenda_omie`, `agenda_fuso`, `email_prazo`, `erros` |
| [CMV](#cmv) | `docs/memoria/cmv.md` | `cmv`, `cmv_conferencia`, `grupos_cmv`, `ciclos`, `relatorios` |
| [Portal de Clientes](#portal-de-clientes-ex-reservas) | `docs/memoria/reservas.md`, `catalogos.md` | `reservas_config`, `reservas_disponibilidade`, `reserva_duracoes`, `reservas_salao`, `reserva_site`, `catalogos`, `catalogo_produtos`, `produto_catalogo`, `publico`, `pedidos`, `traducao`, `cardapio_vivo`, `cardapio_pedido`, `cardapio_testes` |
| [Etiquetas](#etiquetas) | `docs/memoria/etiquetas.md` | `etiquetas` |
| [Precificação](#precificação) | `docs/memoria/precificacao.md` | `precificacao`, `preco_custo` |
| [Patrimônio](#patrimônio) | `docs/memoria/patrimonio.md` | `patrimonio` |
| _(transversal)_ | `docs/memoria/_transversais/` | `paginacao`, `exportacoes` |

---

## Cadastros

Produtos, pessoas e as tabelas de apoio — o que todo o resto referencia.

- **Rotas:** `produtos.py`, `fornecedores.py`, `cadastros.py`
- **Serviços:** `produtos_vinculo.py`, `kits.py`, `precos.py`, `troca_de_unidade.py`, `openfoodfacts.py`, `pdv/categorias.py` (Categorias do PDV — tela no menu PDV, rota em `pdv.py`)
- **Telas:** `produtos/`, `produtos/[id]/`, `produtos/duplicados/`, `produtos/ean-das-notas/`, `fornecedores/`, `cadastros/`
- **Permissões:** `cadastros.produtos`, `cadastros.fornecedores`, `cadastros.categorias`, `cadastros.setores`, `cadastros.locais`, `cadastros.unidades_medida`

⚠️ **"Pessoa" é `fornecedores`**, e a tabela não foi renomeada: desde a migração
055 ela guarda quem compra, quem trabalha e quem consome. `fornecedor = true`
distingue.
⚠️ **Mas quem reserva mesa pelo site NÃO mora aqui** (migração 082): fica em
`reserva_clientes`, do módulo Reservas. O esboço dizia o contrário, e a razão de
ter mudado está em `docs/memoria/reservas.md` — foi esta tabela que recebeu 888
clientes do Omie por engano, e o filtro por etiqueta existe para separá-los.

⚠️ **A unidade de estoque é o denominador de tudo** — trocá-la converte custo,
mínimo, máximo e as embalagens, e é recusada em produto que já tem razão.

## Produção

- **Rotas:** `fichas.py`, `producao_agenda.py`
- **Serviços:** `producao_agenda.py`, e o custo da ficha vive em `custos.py`
- **Telas:** `fichas/`, `producao/` (roteiros `verificar-setor-produz.mjs` e `verificar-operacional.mjs`, que cobre também Ajustes e os acessos de uma tarefa só)
- **Permissões:** `fichas.visualizar`, `fichas.editar`, `fichas.homologar`, `fichas.custos`, `producao.agenda`, `producao.registrar` (produzir; migração 169)

⚠️ **A ficha é versionada e o custo é congelado no uso** — recalcular depois
faria a produção de ontem mudar de valor sozinha.

## Compras

Notas de entrada (XML, digitação, conciliação e lançamento no razão), a ordem de compra e o recebimento de notas.

- **Rotas:** `notas.py`, `ordens_compra.py`, `recebimentos.py`, `compras_painel.py` (o painel, 10/12/2026)
- **Serviços:** `nfe_xml.py`, `ean_das_notas.py`, `notas_lote.py` (lançar as conciliadas de uma vez, com prévia), `ordens_compra.py`, `recebimentos.py` (suíte `smoke_recebimentos.py`)
- **Nota RECEBIDA** (migração 168): `POST`/`DELETE /notas/{id}/receber`, com o nome de quem recebeu; suíte `smoke_nota_recebida.py`
- **Telas:** `compras/painel/` (variações de preço de compra por produto/fornecedor/categoria — serviço `compras_painel.py`, suíte `smoke_compras_painel.py`, roteiro `verificar-compras-painel.mjs`), `compras/`, `compras/[id]/`, `compras/nova/`, `compras/ordens/` (pedir por lista é o padrão — `por-lista.tsx`, `?modo=item` para um por vez; janela de sugestões do mínimo, `?sugestoes=1`; roteiro `verificar-ordens-compra.mjs`; a leitura da lista em `services/ordens_compra_lista.py`, suíte `smoke_ordem_lista.py`), `compras/recebimentos/` (roteiro `verificar-recebimentos.mjs`)
- **Permissões:** `compras.notas`, `compras.conciliar`, `compras.lancar`, `compras.ordem_solicitar`, `compras.ordem_ver_todos`, `compras.ordem_aprovar`, `compras.ordem_comprar`, `compras.receber`

⚠️ **A nota só vira estoque no LANÇAMENTO**, não na importação: o XML entra como
documento, e é a conciliação item→produto que decide o que baixa.
⚠️ **A ordem de compra não toca o estoque**: "comprado" é aviso entre pessoas (migração 158).
🔑 **E passa por aprovação** (migração 165): o pedido de quem não tem `compras.ordem_aprovar`
nasce em "Aguardando aprovação"; aprovado vai para A comprar, recusado para Recusados.
Sem `compras.ordem_ver_todos` (nem comprar ou aprovar), cada um vê só os próprios pedidos (166).

## Custos

Tudo que decide quanto uma coisa custa.

- **Serviço central:** `custos.py` — **o único lugar que sabe quanto custa um insumo**
- **Também:** `precos.py`, `memoria_calculo.py`, o ajuste de custo em `ajustes.py`, a conferência da referência em `custo_referencia.py`, o custo centralizado numa loja em `custo_central.py` (rotas `/empresa/custo-central`, cartão em `empresa/custo-centralizado.tsx`, migração 208)
- **Telas:** o cartão de custo em `produtos/[id]/custo.tsx`, os relatórios de memória, e `precos/` (preço × custo no tempo — o começo da Precificação, `docs/precificacao-estudo.md`)

🔑 **A ordem de precedência é a da confiança:** custo médio do razão → último
preço do fornecedor → `produtos.custo_referencia`. O médio é o que a casa pagou;
a referência é o que outro sistema acha.

⚠️ **Custo em `numeric` com 6 casas, jamais float.**

## Estoque

Saldos, movimentos, ajustes, inventário e transferências entre lojas.

- **Rotas:** `estoque.py`, `ajustes.py`, `inventario.py`, `transferencias.py`, `alertas.py`
- **Serviços:** `estoque.py` (**a única porta de escrita no razão**), `ajustes.py`, `inventario_selecao.py`, `transferencias.py`, `alertas.py`
- **Painel, aba "Entradas por nota"** (1.3.30): `GET /estoque/painel/entradas`, `services/painel_entradas.py`, tela `estoque/painel/entradas.tsx`, relatório `entradas-por-nota`; suíte `smoke_painel_entradas.py`, roteiro `verificar-entradas-nota.mjs` (que cobre também a nota recebida)
- **Telas:** `estoque/`, `ajustes/`, `inventario/` (roteiro `verificar-parcelas.mjs`), `transferencias/` (remessas entre lojas), `rede/`, `alertas/`
- **Transferências** (03/12/2026): telas `estoque/transferencias/` (lista) e `estoque/transferencias/nova/` (o lote), `lib/transferencias-estoque.ts`; o histórico em `GET /tarefas/transferencias` (`services/tarefas.py`, sobre `tarefa_envios`); suíte `smoke_transferencias_historico.py`, roteiro `verificar-transferencia-lote.mjs`
- **Solicitação entre lojas POR ITEM** (209, tela única com a remessa como status): rota `solicitacoes_loja.py` (`/solicitados`), serviço `solicitacoes_loja.py` (pedir, destinos remessa/ordem de compra, remessa programada, ganchos da ordem e da remessa), tela `estoque/solicitacoes/` (`partes/form-solicitar`, `janela-remessa`, `lista-remessas`) e `transferencias/[id]/programada.tsx`, `lib/solicitados.ts`, relatório `solicitados`; permissões `estoque.solicitar` (pedir) e `estoque.transferencias` (atender); suítes `smoke_solicitados.py`, `smoke_mcp_remessas.py`, roteiro `verificar-solicitados.mjs`. A 178 (`solicitacoes.py`, `/solicitacoes`, `estoque/solicitacoes/[id]/`) fica de histórico
- **Gôndolas** (176): rota `gondolas.py`, serviço `gondolas.py` (planograma, `local_da_venda`, reposição, fim do dia), telas `gondolas/`, `gondolas/reposicao/` (com Fim do dia e Indicadores) e `gondolas/conferir/`; relatório `gondolas`; suíte `smoke_gondolas.py`, roteiro `verificar-gondolas.mjs`
- **Permissões:** `estoque.saldos`, `estoque.entradas`, `estoque.saidas`, `estoque.perdas`, `estoque.ajuste`, `estoque.custo`, `estoque.inventario`, `estoque.inventario_criar`, `estoque.transferencias`, `estoque.transferencia_receber`, `estoque.solicitar`, `estoque.retroativo`, `gondolas.configurar`, `gondolas.repor`, `gondolas.conferir`

⚠️ **`estoque_movimentos` é append-only.** Correção é estorno, nunca `UPDATE` ou
`DELETE` — e é por isso que trocar a unidade de um produto com razão é recusado.

## Tarefas da equipe (atravessa Estoque, Produção e Compras)

A tela simples de quem opera: produzir, transferir, receber, pedir compra, contar, registrar
perda e avisar que chegou uma nota, em poucos toques (migração 172). Estudo em [`docs/operacional-estudo.md`](docs/operacional-estudo.md);
as decisões estão na memória de Estoque.

- **Rotas:** `tarefas.py` · **Serviço:** `tarefas.py` (não tem regra de estoque própria: chama quem já faz)
- **Telas:** `tarefas/` e as de dentro; `lib/tarefas.ts` (envio sem duplicar), `lib/fila-contagem.ts`
  (a contagem sem internet) e `lib/contagem.ts` (o que as duas telas de contagem dividem)
- **Permissões:** a chave de cada tarefa. A tela simples é a marca do papel (`papeis.tela_simples`)
- **Suítes:** `smoke_tarefas.py` e `verificar-tarefas.mjs`

## Vendas

- **Rotas:** `vendas.py`, `consumo.py` (Meu consumo), `receber.py`, `pdv.py`, `caixa.py` (conferência do caixa e taxas por forma, suíte `smoke_caixa.py`)
- **Serviços:** `consumo_pessoa.py`, `receber.py`, `painel_vendas.py`, `vendas_motivos.py`, `venda_pagamentos.py` (as finalizadoras do PDV, suíte `smoke_venda_pagamentos.py`), `services/pdv/`
- **Telas:** `vendas/`, `vendas/painel/`, `vendas/motivos/` (roteiro `verificar-motivos.mjs`), `vendas/[id]/`, `vendas/caixa/`, `vendas/lancar/`, `vendas/por-pessoa/`, `vendas/sem-vinculo/`, `receber/`, `receber/lotes/[id]/`, `meu-consumo/` (`consumo/` só redireciona), `pdv/` (menu PDV: espelho só leitura dos cadastros do PDV, `services/pdv/espelho.py`, suíte `smoke_pdv_espelho.py`; perfis tributários, `services/pdv/perfis_tributarios.py`, suíte `smoke_perfis_tributarios.py`)
- **Permissões:** `cmv.painel`, `cmv.relatorios`, `cmv.fechamento`, `consumo.periodos`, `vendas.caixa`, `pdv.consultar`

🔑 **Contas a receber (22/10/2026, migração 129) substituiu o período de consumo.**
"Em aberto" é a venda com pessoa SEM lote (`vendas.id_consumo_lote`), nunca uma
conta de datas. Um lote por pessoa; baixa só do lote inteiro. O consumo de pessoa
NÃO exige mais ciclo aberto.

🔑 **O PDV mora AQUI, e não em Integrações** (decidido em 09/09/2026). É a única
integração que não fica com as outras, e a razão é o que ela alimenta: o Omie
traz cadastro e nota, então pertence ao Administrativo; o PDV traz **venda**, que
é este módulo. Quem for corrigir um cupom que entrou errado abre Vendas, não
Integrações — e é por essa pergunta que o mapa se organiza, não pela natureza
técnica de "ser uma integração".

## Administrativo

Empresa, lojas, parâmetros, integrações e usuários.

- **Rotas:** `empresa.py`, `usuarios.py`, `tokens_api.py`, `oauth.py`, `mcp.py`, `papeis.py`, `autenticacao.py`, `omie.py`, `email_config.py`, `historico.py`, `inicio.py`, `assistente.py`, `melhorias.py`
- **Serviços:** `services/omie/`, `agenda_integracao.py`, `email.py`, `segredos.py`, `senhas.py`, `oauth.py`, `mcp_ferramentas.py`, `assistente.py`, `assistente_conversa.py`, `transcricao.py`, `assistente_acoes.py`, `assistente_bomdia.py`, `assistente_equipe.py`, `melhorias.py`
- **Telas:** `empresa/`, `lojas/`, `usuarios/`, `papeis/`, `integracoes/`, `perfil/`, `auditoria/`, `trocar-senha/`, `melhorias/`
- **Permissões:** `admin.empresa`, `admin.unidades`, `admin.usuarios`, `admin.papeis`, `admin.integracoes`, `admin.auditoria`, `integracao.omie`, `integracao.pdv`, `integracao.claude`, `integracao.whatsapp_assistente`, `integracao.whatsapp_lancar`, `melhorias.abrir`, `melhorias.gerir`

⚠️ **Credencial de integração é cifrada** (`segredos.py`) e **não se promove por
merge**: `api/.env` está fora do versionamento de propósito.

🔑 **Conector do Claude (MCP)** em `POST /mcp`, cadastrado no claude.ai pela URL, com
login OAuth (`oauth.py`) e a permissão `integracao.claude`. Cada conexão é uma linha de
`tokens_api` (migrações 074/075), **só de leitura**, que age como o usuário e se revoga em
Usuários ou em Perfil ▸ Claude. As ferramentas são rotas que já existem, chamadas por dentro
(`mcp_ferramentas.py`): 62 de leitura e, só para chave gerada à mão com "permite alterar",
7 de gravação (conciliar nota, criar e corrigir produto, fundir repetidos, lançar nota).
A auditoria marca o que veio por ali (`origem = claude`, migração 077). Detalhes na
memória do módulo.

🔑 **Assistente no WhatsApp** (migração 151, etapa 1 de 5): o funcionário vincula o próprio
WhatsApp em Perfil (código mandado do aparelho) e fala com UM número da casa, configurado em
Integrações ▸ Assistente e compartilhado entre as lojas. Desde a etapa 2 (migração 152) o Claude
responde consultas com as ferramentas de LEITURA do conector, como o próprio usuário. Desde a etapa 3
(migração 153) também ouve áudio, transcrito pela OpenAI ou pela Groq (`transcricao.py`). Na etapa 4
(migração 154) lança produção, só depois do botão Confirmar numa prévia do sistema
(`assistente_acoes.py`, permissão `integracao.whatsapp_lancar`). E na etapa 5 (migração 155)
manda um "bom dia" (modelo aprovado da Meta) com a contagem da agenda, para quem pediu no Perfil
(`assistente_bomdia.py`). Por enquanto só reconhece quem escreve; as etapas seguintes vão usar as mesmas
ferramentas do conector. Estudo em `docs/assistente-whatsapp-estudo.md`.

## CMV

- **Rotas:** `cmv.py`
- **Serviços:** `cmv.py`, `cmv_grupos.py`, `periodos.py`, `relatorios.py`, `memoria_calculo.py`, `cmv_conferencia.py` (o que distorce o período, antes de fechar)
- **Telas:** `cmv/`
- **Permissões:** `cmv.painel`, `cmv.relatorios`, `cmv.fechamento`, `cmv.grupos`, `cmv.reabrir`

🔑 **`CMV real = estoque inicial + compras − estoque final`**, e o teórico sai da
ficha. A diferença entre os dois é a variância, que é o número que interessa.

O painel é **uma tela de sete abas** (16/09/2026): `A conta` (a cascata da
subtração), `Quebra por <eixo>`, `Curva ABC`, `Margem por prato`,
`Movimentação`, `O que subiu de preço` e `Memória de cálculo`. O **recorte** fica
no cabeçalho e vale para todas: período, `escopo` (`loja` ou `empresa`) e `eixo`
(`loja`, `local`, `setor`, `categoria`, `grupo`, `produto`).
⚠️ **Percentual não se soma**: no escopo de empresa, food cost e cobertura de
ficha são REFEITOS dos totais — é por isso que a apuração devolve
`receita_com_custo` em reais e não só a cobertura em %.

---

## Portal de Clientes (ex-Reservas)

🔑 **Renomeado em 24/09/2026** (pedido do dono, migração 088): o módulo cresceu além
da mesa — é tudo o que o cliente vê no site. Mudou o NOME (menu, telas, parâmetro
da loja, módulo no catálogo de permissões); ⚠️ as chaves `reservas.*`/`catalogos.*`,
as rotas `/reservas/...`, a coluna `parametros.reservas_ligado` e os arquivos
`reservas.md`/`catalogos.md` ficaram, de propósito. Menu: Portal de Clientes →
Configuração · Reservas (Agenda, Salão) · Clientes · Fidelidade (Prêmios,
Configuração) · Vales (Cadastro, Emissão, Usar vale, Venda pelo site) · Catálogos. Pedidos virou grupo próprio do menu em 14/12/2026 (Orçamentos, Painel, Lista, Produção (OS)), na seção Gestão, ainda só com o Portal ligado. A OS (218): rota `ordens_servico.py` (`/ordens-servico`), serviço `ordens_servico.py`, telas `pedidos/producao/`, permissão `pedidos.producao`, suítes `smoke_ordens_servico.py` e `verificar-os.mjs`. Etapa 4 (219): saída para entrega, repetir pedido, `capacidade_producao`; suítes `smoke_pedidos_etapa4.py` e `verificar-pedidos-etapa4.mjs`. Crédito do cliente (220): serviço `creditos_cliente.py`, rotas `/pedidos/creditos*` e `/pedidos/{id}/usar-credito`, tela `pedidos/creditos/`, relatório `creditos-clientes`; suítes `smoke_creditos_cliente.py` e `verificar-creditos.mjs`. Montagem do espaço e desconto por quantidade (221): tabela `regra_desconto_quantidade`, rotas `/orcamentos/previa-totais` e `/orcamentos/regra-desconto`, tela `pedidos/desconto-quantidade/`, permissão `pedidos.regras`; suíte `smoke_desconto_quantidade.py` (roda dentro do processo).

- **Rotas:** `reservas.py`, `fidelidade.py`, `vales.py` (o modelo do vale), `vales_emissao.py`, `vales_site.py` (a chave Pix e as rotas públicas da venda pelo site), `vales_uso.py` (saldo, baixa e estorno no caixa), `catalogos.py`, `pedidos.py`, `orcamentos.py` (215: a proposta antes do pedido), `traducao.py` (o cardápio em EN/DE), `publico.py` (o site do cliente), `cardapio_vivo.py` (o cardápio da mesa, `/publico/cardapio/...` e `/cardapio-vivo/...`), `produto_cardapio.py` (vídeo, restrições e adicionais do produto). Serviços do Cardápio Vivo: `cardapio_vivo.py`, `cardapio_pedido.py` (pedido da mesa, chamados, identificação), `cardapio_atencao.py` (o painel Atenção × Vendas), `cardapio_testes.py` (testes A/B e sugestões de destaque)
- **Serviços:** `reservas.py`, `reservas_agenda.py` (a regra de disponibilidade),
  `reserva_clientes.py` (quem reserva pelo site, e o limite de abuso),
  `reservas_plano.py` (o Plano de ação: VIPs, organizadores e adormecidos para chamar de volta),
  `reservas_painel.py` (o Painel: dia da semana, mês, objetivo, horário, grupos grandes, ano contra ano e sazonalidade),
  `clientes_painel.py` (o Painel de clientes: base, novos, idade × gênero, cidades, origem, aniversariantes),
  `importacao_leadsfood.py` (contatos, reservas, selos e prêmios do sistema anterior),
  `vales.py` (o modelo do vale, o desconto e o PDF dele), `vales_emissao.py` (pedido, pagamento, código e os vales antigos, 177),
  `vales_site.py` (a venda pelo site: vitrine, compra, comprovante), `pix.py` (o Pix copia e cola com valor), `vales_uso.py` (o uso: saldo, baixa com cupom, estorno),
  `catalogos.py` (a capa), `catalogo_conteudo.py` (o cardápio montado por produtos),
  `pedidos.py` (o pedido pelo cardápio — NÃO vira venda; a casa lança no PDV),
  `pedidos_casa.py` e `orcamentos.py` (215: o pedido digitado e o orçamento com versões, PDF e aprovado → pedido),
  `traducao.py` (Claude Haiku traduz ao salvar; corrigido à mão não é sobrescrito)
- **Telas:** `reservas/agenda/`, `reservas/salao/`, `reservas/configuracoes/`,
  `reservas/clientes/` (o grid dos cadastrados), `reservas/plano-de-acao/`, `reservas/painel/`, `reservas/clientes/painel/`, `reservas/clientes/importar/`, `fidelidade/`, `vales/`, `catalogos/`, `pedidos/`
- **Permissões:** `reservas.ver`, `reservas.editar`, `reservas.configurar`,
  `vales.ver`, `vales.editar`, `vales.emitir`, `vales.confirmar`, `vales.ver_codigo`, `vales.site`, `vales.baixar`, `vales.estornar`, `vales.prorrogar`, `vales.relatorio`, `catalogos.ver`, `catalogos.editar`, `pedidos.ver`, `pedidos.operar`, `pedidos.orcamentos`, `pedidos.regras`

🔑 **É o primeiro módulo LIGADO POR LOJA** (`parametros.reservas_ligado`,
migração 068). Desligado, ele não existe: sem grupo no menu, com as rotas
recusando 409 e com as chaves `reservas.*` fora do catálogo de permissões.

⚠️ Construído até aqui: a **configuração** (três horas por dia — abre, fecha e
última reserva — e permanência por faixa), o **salão** (salões, mesas e a junta
entre vizinhas), a **regra de disponibilidade**, a **reserva pelo balcão** (com
ciclo de status, remarcar e bloqueios) e a **reserva pelo site**, com o cadastro
de quem marca.

🔑 **O SITE DO CLIENTE é o terceiro artefato da casa** (21/09/2026): `site/`,
um `index.html` estático que vai para `reservas.botanedeliecafe.com.br` e lê a
MESMA API por `/publico/{loja}/...` — o único router sem permissão.
Três portas: **Reserve sua Mesa**, **Cardápios** (os catálogos ativos, no ar e
com PDF) e **Entre em contato** (abre o WhatsApp da empresa).
⚠️ **O CORS volta a existir**: front separado em outro domínio precisa da origem
em `CORS_ORIGINS`, senão o site abre e não carrega nada.

🔑 **A reserva pelo site GRAVA** (migração 082, 21/09/2026): telefone primeiro,
cadastro de quem é novo (nome, gênero, cidade) em `reserva_clientes`, e a mesa
alocada pela MESMA `reservas_agenda.criar` do balcão.
⚠️ **São as duas únicas rotas públicas que ESCREVEM no sistema**, e por isso as
únicas com limite: 3 reservas vivas por telefone e 20 tentativas por hora por
origem — esta guardada como hash, não como endereço.
⚠️ **A porta nasce FECHADA** (`reserva_config.aceita_online`) e exige salão e
mesas cadastrados: sem eles não há horário a oferecer.
⚠️ **O telefone CONFIRMA o nome, não o revela** (`M••••• D•••••`) — sem isso o
site seria uma consulta aberta de telefone→nome, sem login nenhum na frente.

🔑 **O CATÁLOGO é daqui** (migração 079, 21/09/2026): a capa do que o site de
reservas apresenta — nome, **origem `PDF`** (o arquivo importado), período de
publicação e situação (`RASCUNHO` · `ATIVO` · `INATIVO`). **É só o cabeçalho.**
⚠️ De cada LOJA, e **vários ATIVOS convivem**: não há trava de um só nem de
períodos sobrepostos — quem publicar no site precisará de uma regra que escolha
entre eles, e ela não existe ainda.
⚠️ **`PDF` é arquivo, não `PDV`** — o módulo nasceu com a sigla errada.
🔑 **"No ar hoje" não é o mesmo que ATIVO**: um ativo com período vencido não
está publicado. Quem responde é o servidor, e a tela mostra em coluna própria.

🔑 **A regra de disponibilidade mora em UM lugar** (`reservas_agenda.py`): a tela
consulta a mesma que a gravação aplica. "Esgotado" depende do TAMANHO DO GRUPO, a
alocação é por MESA (não por soma de lugares), mesa inteira ganha da junta, e a
verificação e a gravação acontecem na mesma transação com trava por (loja, dia).

🔑 **`lugares` (o confortável) e `capacidade_max` (com a cadeira extra) são dois
números**: a alocação usa o máximo, os relatórios usam os lugares. E `maior_grupo`
existe para ser comparado com `teto_online` — teto maior que a maior junta é uma
promessa que o salão não cumpre.

---

## Etiquetas

Etiquetas de validade do que se PRODUZ e do que se ABRE (e do que se descongela), com QR
para consultar, dar baixa e descartar como perda. Estudo em
[`docs/etiquetas-estudo.md`](docs/etiquetas-estudo.md).

- **Rotas:** `etiquetas.py`
- **Serviços:** `etiquetas.py` (validade, emissão, PDF, baixa); a produção chama
  `etiquetas.validade_da_producao` para o lote; o descarte passa por `estoque.lancar`
- **Telas:** `etiquetas/` (imprimir), `etiquetas/painel/`, `etiquetas/e/[codigo]/` (o QR),
  `etiquetas/configuracao/`; atalho em `producao/`
- **Permissões:** `etiquetas.imprimir`, `etiquetas.descartar`, `etiquetas.configurar`
- **Migração:** `100_etiquetas.sql`, `107_etiqueta_uso_parcial.sql`

⚠️ **Descartar é perda no razão** (`SAIDA_PERDA`, `origem_tipo = 'ETIQUETA'`), nunca apagar.
⚠️ **"Usei uma parte" NÃO é razão**: diminui a quantidade da etiqueta (`etiqueta_usos`) e não
toca o estoque — o consumo já entra pela venda ou pela produção.

## Precificação

Quanto cada produto DEVERIA custar ao cliente, e como preço e custo andaram. Estudo e protótipo
em [`docs/precificacao-estudo.md`](docs/precificacao-estudo.md).

- **Rotas:** `precificacao.py`; a evolução de preço × custo mora em `cmv.py` (`/cmv/preco-custo/{id}`)
- **Serviços:** `precificacao.py` (**o único lugar que sabe a conta do preço**), `preco_custo.py`
- **Telas:** `precificacao/` (analisar e aplicar), `precificacao/configuracao/` (roteiro `verificar-precificacao-config.mjs`), `precos/`
- **Permissões:** `precificacao.analisar`, `precificacao.aplicar`, `precificacao.configurar`
- **Migração:** `105_precificacao.sql`

🔑 **A conta é o markup divisor**: `preço = custo direto ÷ (1 − soma dos percentuais sobre a
venda)`, com a margem dentro da soma. ⚠️ O sugerido é o PISO, não o alvo.

⚠️ **Por loja, podendo seguir outra** — e cada linha vale para tudo, para uma categoria ou
para um setor; a mais específica de mesmo nome substitui a geral.

## Financeiro

Contas a pagar e o **contas a receber geral** (217: pedidos por parcela e lançados à mão); no menu, também o
"Consumo da equipe" (o antigo contas a receber do consumo, cujo código e memória continuam em Vendas).
Memória: [`docs/memoria/financeiro.md`](docs/memoria/financeiro.md).

- **Rotas:** `contas_pagar.py`, `contas_receber.py` (217, `/contas-receber`), `financeiro_anexos.py` (anexos das contas a pagar e dos lotes a receber, migração 205; serviço `financeiro_anexos.py`, suíte `smoke_financeiro_anexos.py`, componente `components/anexos-financeiro.tsx`)
- **Serviços:** `contas_pagar.py` (com o laço da baixa automática, em `main.py`, que também gera
  as contas fixas do mês), `contas_fixas.py` (etapa 3, migração 167) e `fluxo_caixa.py` (etapa 4,
  sem migração: só calcula), `contas_receber.py` (217: os títulos; o pedido chama `gerar_do_pedido`)
- **Telas:** `financeiro/painel/`, `financeiro/fluxo/` e `financeiro/pagar/` (com a janela das contas fixas em
  `fixas.tsx`; roteiro `verificar-contas-pagar.mjs`, que cobre as três), `financeiro/receber/` (217; roteiro
  `verificar-pedido-pagamento.mjs`); `receber/` (Consumo da equipe) mora em Vendas
- **Relatórios:** `contas-pagar`, `contas-receber`, `contas-fixas`, `pagamentos-pessoa`, `painel-financeiro`, `fluxo-caixa`
- **Permissões:** `financeiro.pagar_ver`, `financeiro.pagar_lancar`, `financeiro.pagar_baixar`,
  `financeiro.receber_ver`, `financeiro.receber_baixar`
- **Suítes:** `smoke_contas_pagar.py`, `smoke_contas_fixas.py`, `smoke_fluxo_caixa.py` e `smoke_contas_receber.py`

⚠️ **Não entra no CMV nem no estoque.** A pessoa é do cadastro de Pessoas (que ganhou a chave Pix).

## Patrimônio

Os bens da casa (equipamentos, móveis), **um registro por item físico**, com plaqueta de QR,
importação da planilha de inventário e a manutenção (plano de preventiva, histórico, alertas).
Pedido do dono em 27/10/2026 — etapas 1 e 2 da proposta; a **conferência pelas plaquetas**
(etapa 3) e o **valor com a depreciação** (etapa 4) em 28/10/2026.

- **Rotas:** `patrimonio.py`
- **Serviços:** `patrimonio.py` (cadastro, status da preventiva, manutenção, alertas, plaqueta),
  `patrimonio_planilha.py` (a importação), `planilha_xlsx.py` (lê .xlsx sem biblioteca),
  `patrimonio_conferencia.py` (abrir, ler, fechar com transferência/baixa),
  `patrimonio_valor.py` (a depreciação linear e o valor numa data),
  `patrimonio_omie.py` (a situação no Omie dos custos — só leitura, na hora)
- **Telas:** `patrimonio/` (lista + resumo por setor), `patrimonio/[id]/` (ficha e manutenção;
  `novo` cria), `patrimonio/importar/`, `patrimonio/b/[codigo]/` (o QR — e a leitura da conferência no aparelho que confere),
  `patrimonio/conferencias/` e `[id]/` (a leitura), `patrimonio/valor/` (o valor), `components/leitor-qr.tsx` (câmera),
  `produtos/[id]/bens.tsx` (os bens do
  produto Patrimônio); roteiro
  `verificar-patrimonio.mjs`
- **Relatórios:** `patrimonio` (as colunas da planilha da casa), `patrimonio-manutencoes` e
  `patrimonio-valor`;
  a folha `exportar/conferencia-patrimonio/{id}`
- **Permissões:** `patrimonio.ver`, `patrimonio.cadastrar`, `patrimonio.manutencao`,
  `patrimonio.conferir`
- **Migração:** `139_patrimonio.sql`, `140_conferencia_patrimonio.sql`,
  `141_depreciacao_patrimonio.sql`, `156_manutencao_causa_garantia.sql`,
  `157_patrimonio_ficha_entrega2.sql`
- **Suítes:** `smoke_patrimonio.py`, `smoke_patrimonio_conferencia.py`,
  `smoke_patrimonio_valor.py`, `smoke_patrimonio_ficha2.py`

⚠️ **Não é estoque**: nada aqui escreve no razão. O produto do tipo PATRIMONIO continua sendo
quantidade; o bem é o item, com série, garantia e história próprios.
⚠️ **A próxima preventiva e o status são calculados na consulta**, nunca gravados.

## Transversal

O que não pertence a um módulo e atravessa todos. Fica em
[`docs/memoria/_transversais/`](docs/memoria/_transversais/).

| | |
|---|---|
| `padroes-de-ui.md` | paginação, modais, avisos, componentes |
| `exportacao-e-relatorios.md` | o catálogo de exportação (CSV/PDF) e seus filtros |
| `infra-e-deploy.md` | migrações, agendador, SMTP, App Platform |
| `geral.md` | lições de teste e o que não caiu em nenhum módulo |

- **Rotas:** `exportacoes.py`  ·  **Tela:** `exportacao/`
- **Serviços:** `exportacao.py`, `exportacao_catalogo.py`, `paginacao.py`

### Análise: Relatórios e Estúdio BI (1.3.0, 05/11/2026)
- **Telas:** `relatorios/` (catálogo por área, filtros de `CamposDoRelatorio`, prévia em folha) e
  `bi/` (o Estúdio: fontes, ligações, campos, período, prévia e salvar)
- **Rotas:** `exportacoes.py` (`/exportar/{relatorio}/dados`, a prévia) e `bi.py` (`/bi/fontes`,
  `/bi/consultar`, `/bi/relatorios` + executar/exportar)
- **Serviços:** `bi.py` (lista branca de fontes, campos e ligações; monta o SQL; só leitura) e
  `exportacao_catalogo.GRUPOS` (a área de cada relatório)
- **Migração:** 149 (`bi_relatorios`, permissões `bi.estudio` e `relatorios.personalizados`)
- **Suítes:** `smoke_bi.py`, `verificar-bi-relatorios.mjs`

### Preferências de tela e grid configurável (1.3.0)
- **Rota:** `preferencias.py` (`/preferencias/{chave}`, só a do próprio usuário) · **Migração:** 148
- **Componente:** `components/grade-configuravel.tsx` — em Produtos, Fichas, Patrimônio e Clientes
- **Suítes:** `smoke_preferencias.py`, `verificar-grade-produtos.mjs`

---

## Como usar isto

**Ao corrigir um defeito:** identifique o módulo pela tela ou pela rota, leia
`docs/memoria/<módulo>.md` **antes** de abrir o código, e rode as suítes daquele
módulo depois. A bateria inteira só antes de promover.

**Como rodar**, com a API de pé na 9200 e o web na 3100:

| O quê | Comando |
|---|---|
| Uma suíte | `python tests/smoke_<nome>.py` (da pasta `api`) |
| A bateria da API inteira | `python tests/rodar_tudo.py` (da pasta `api`) |
| A bateria de navegador | `node scripts/verificar.mjs` (da pasta `web`) |

⚠️ **Uma suíte de cada vez, nunca em paralelo** — elas escrevem na mesma base
local, e duas ao mesmo tempo disputam saldo e código. A falha que isso produz
não parece concorrência: parece um defeito de estoque.

**Ao implementar algo novo:** o módulo diz onde a rota, o serviço e a tela devem
nascer, e qual arquivo de memória recebe a decisão no fim. Toda decisão que
custou caro vira entrada lá — é isso que impede o próximo de repetir.

⚠️ **Um recurso que cruza módulos existe e é normal** — a colheita de EAN nasce
em Compras e escreve em Cadastros; o consumo por pessoa é Vendas mas usa Custos.
Nesse caso a decisão vai na memória do módulo **dono da regra**, com um ponteiro
no outro.
