# PDV Legal × Botané — análise dos campos (15/12/2026)

Pedido do dono: *"analisa no PDV quais campos temos que podemos trazer para o botane, pensando isto para a
integração futura, como campos financeiro e outros que são necessários para que o pdv funcione da maneira
adequada"*. Feita pela credencial do ar, **só leitura** (autorizado pelo dono), pelo menu PDV da 1.3.139:
22 cadastros puxados (21 ok; `oem/configuracoes` recusa com 401 — é rota de parceiro) e 30 modelos da API lidos.
Os números abaixo são da Matriz (filial 30638). O detalhe campo a campo fica no próprio sistema
(PDV ▸ cada cadastro ▸ Campos, e PDV ▸ Campos da API).

## 1. O que a API exige numa gravação

🔑 **Quase nada é obrigatório no papel.** Das gravações lidas (`produtos/save|update`, `grupoprodutos/save`,
`tabelapreco/save`, `formapagamentopdv/save`, `integrador/savePedido`), só `tabelapreco/save` marca algo:
`CodProduto`. Por isso o "necessário para o PDV funcionar" sai do que **está preenchido em 100% dos registros
reais** — é o que o PDV usa de fato, e mandar vazio quebraria a venda ou a nota.

## 2. Produto (729 no PDV, 57 campos)

| Campo do PDV | Preenchido | No Botané hoje |
|---|---|---|
| `codigo`, `codigoVenda` | 729 / 728 | `codigo_pdv` (+ apelidos) |
| `descricaoCupom`, `descricaoDetalhada` | 729 | `nome_curto`, `nome` |
| `codGrupo` / `nomeGrupo` | 729 (31 grupos) | **Categoria do PDV** (1.3.138) — 728 vinculados |
| `codigoImpressora` / `nomeImpressora` | 726 (6 impressoras) | setor (sem código do PDV) — **falta de-para** |
| `unidade` | 729 (3 valores) | `um_estoque` |
| `codigoNCM` | 726 | `ncm` |
| `codigoCest` | 714 | **não existe** |
| `origem` | 729 (sempre "N") | **não existe** (fiscal) |
| `baixaEstoque`, `tipoBaixaEstoque`, `localEstoque` | ~728 | controle próprio (não espelhar) |
| `status` | 456 ativos / 273 inativos | `ativo` |
| `permiteDesconto`, `incideAcrescimo` | 716 / 728 | **não existem** |
| `chamaModificadores` | 103 | adicionais do produto (existem) |
| `chamaQuantidade`, `pedePrecoVenda`, `autoAtendimento`, `campoFracionado` | poucos | **não existem** (comportamento do caixa) |
| `descrProducao` | 91 | **não existe** (texto da comanda/produção) |
| `descrTabletQrCodeMesa` | 728 | **não existe** (nome no QR da mesa) |
| `codigoEAN` | 1 | `codigo_barras` |
| `codRefExterna`, `codGrupoExterno` | 1 / 0 | o nosso id — só serão usados no envio |

Sem uso na conta (zerado em todos): estoque mín./máx., validade, balança, unidade de compra, fator, imagem,
destaque, favorito, impressora 2, franquia. **Não precisam existir aqui.**

## 3. Preço e impostos (732 na tabela da Matriz, 33 campos)

| Campo | Preenchido | No Botané |
|---|---|---|
| `valor` | 718 (14 zerados) | `produto_precos` — **bate em quase tudo**: só 2 diferentes, 9 sem preço aqui, 4 sem vínculo |
| `valorCusto` | 5 | custo daqui (rico) — o PDV quase não usa; o envio poderia preencher |
| `codCFOP` | 729 (2 valores, 5102…) | **não existe** |
| `codCSOSN` | 729 (2 valores, 102…) | **não existe** |
| `codCST` | 729 (sempre 00) | **não existe** |
| `codICMS_ISS` | 729 (3 valores) | **não existe** |
| `codPisCofins` | 732 (4 valores) | **não existe** |
| `codServico` | 676 | **não existe** |
| `reformaTributaria` (objeto IBS/CBS) | 732 | **não existe** |
| `federal_nacional` (% IBPT) | 26 | **não existe** |
| `pausado` | 4 | — |

🔑 **Este é o bloco que decide se a exportação é segura.** A nota fiscal sai destes campos. Hoje o envio
manda só o preço (lê a linha, troca o `valor`, devolve o resto como veio) — e assim deve continuar até o
Botané ter o perfil fiscal. Proposta: um **perfil tributário** (tabela daqui com CFOP, CSOSN, CST, ICMS,
PIS/COFINS, serviço e o objeto da reforma), ligado à categoria ou ao produto. Como a casa usa 2–4 combinações
só, são poucos perfis, puxados do próprio PDV.

## 4. Financeiro

- **Formas de pagamento** (6): `descr`, `classificacao`, `codclassificacao`, `permiteTroco`, `abreGaveta`,
  `numparcelas`. **TEF, taxa do cartão e prazo estão zerados em todas** — a taxa e o prazo de recebimento
  vivem no Botané (Precificação), não no PDV. Os campos contábeis (`codconta`, `codcatg`) também vazios.
  O Botané já guarda as finalizadoras dos cupons (migração 160).
- **Tipos de desconto** (1): "DESCONTO", digitado, sem percentual, para as duas filiais.
- **Motivos de cancelamento**: nenhum cadastrado (o caixa cancela sem motivo de lista).
- **Taxas de entrega** (4 bairros, `nome`/`valor`/`kmf`): o Botané tem a própria tabela por cidade/bairro
  (1.3.59) — **duas tabelas para a mesma coisa**; candidata a ser mantida igual.

## 5. Operação

- **Filiais** (2: 30638 Matriz, 41748 Raiz): CNPJ, IE, endereço, regime (`codcrt` 1 = Simples), ambiente
  Produção, NFC-e cloud. (Chaves e tokens fiscais são cortados no espelho.)
- **Terminais** (6): nome, série da NFC-e, filial, última venda/comunicação — dá para mostrar no Botané
  "caixa sem comunicar".
- **Usuários do PDV** (9) e **perfis** (5): nome, perfil, ativo, entregador. Ligam com o "quem vendeu".
- **Impressoras** (7) e **modificadores** (1.746 linhas = adicionais por produto, com preço em 184).
- **Pontos de venda** e **promoções**: nenhum cadastrado.

## 6. O que falta no Botané para "manter tudo igual"

Por ordem de importância para uma exportação futura:

1. **Perfil tributário** (CFOP, CSOSN, CST, ICMS, PIS/COFINS, serviço, reforma, CEST, origem) — sem isso não
   se cria produto novo no PDV com nota certa.
2. **De-para setor ↔ impressora** (`setores.codigo_pdv`) — cada produto precisa sair na impressora certa.
3. **Comportamento no caixa**: permite desconto, incide acréscimo, chama quantidade, pede preço, autoatendimento,
   descrição de produção. Pequenos sinalizadores no produto.
4. **Categoria do PDV** — feito (1.3.138).
5. **Preço** — já sincronizado na leitura; diferenças visíveis em PDV ▸ Preço e impostos.
6. Taxas de entrega: decidir qual lado é o dono.

O que **não** precisa vir: estoque do PDV (o Botané é o dono), balança, franquia, campos zerados.
