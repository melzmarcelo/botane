# Vales (Portal de Clientes) — memória

🔑 **De onde veio (01/12/2026):** a cliente fez no Claude uma página "Cartão-presente Botané" (uma
vitrine: valores, Pix estático e comprovante pelo WhatsApp; sem código, saldo nem registro). O dono
pediu para trazer isso para o Botané **por partes pequenas**, começando pelo cadastro.

## Parte 1: o cadastro (migração 170, 01/12/2026)

🔑 **Pedido do dono:** *"Em Portal de Clientes, vamos criar o Menu Vales. Dentro dele, Cadastro: o
usuário vai cadastrar o nome, o período de vigência, colocar a imagem de fundo que será impressa;
sobre a imagem, configurar variáveis que vão aparecer conforme seleção (Valor, Código, Validade,
Nome e Quem irá receber — informações adicionadas depois)."*

- 🔑 **`vale_modelos` é o MODELO, não o vale.** Não tem código, saldo nem dinheiro. O vale emitido
  será outra tabela.
- **Vigência** = o período em que o modelo pode ser **emitido**. A variável VALIDADE é a validade de
  cada vale, definida na emissão. **NOME** = "Quem presenteia". O dono respondeu "ok" aos dois.
- 🔑 **Posição, largura e letra em % da imagem** (a letra, da ALTURA). Em pixel ou milímetro, trocar
  a arte por uma maior tiraria tudo do lugar.
- 🔑 **A tela e o PDF fazem a mesma conta** (`arte-do-vale.tsx` e `services/vales.pdf`): altura de
  linha 1,3, linha de base em 0,99 da letra, Times/Arial na tela e Times/Helvetica no PDF (as larguras
  de letra são as mesmas) e texto maior que a caixa encolhe. ⚠️ Mudar um lado pede mudar o outro. A
  emissão vai usar a MESMA função: a prova só serve se for igual ao impresso.
- ⚠️ **A marcação da caixa é `outline`, não borda:** borda empurra o texto, e a tela deixaria de
  bater com o papel.
- **Prova** (`GET /vales/modelos/{id}/prova.pdf`): dados de exemplo e o carimbo "PROVA — SEM VALOR".
  ⚠️ A loja sai do MODELO, conferida com o que a pessoa enxerga: o `api.abrir` da web não manda
  `X-Unidade`.
- ⚠️ **A imagem fica em `/arquivos`, que é pública: só o FUNDO vai para lá.** O vale pronto, com
  código, nunca. Até 8 MB (`arquivos.ler_enviada` ganhou `limite`; o padrão segue 2 MB) e 40 milhões
  de pixels: arquivo pequeno pode abrir enorme na memória. A coluna se chama `imagem_url` porque
  `arquivos_orfaos` acha o arquivo em uso pelo `url` no nome.
- ⚠️ **Foto de celular tem marca de rotação (EXIF):** o navegador gira e o PDF não. `medir` e `pdf`
  giram também; sem isso, as proporções ficam trocadas.
- Permissões `vales.ver` e `vales.editar` (Administrador e Gerente); quem edita também vê.
- `vale_modelos` está em `PRESERVADAS` do `limpar_dados.py`. Os vales emitidos irão para `OPERACAO`.
- Cobertura: `api/tests/smoke_vales_cadastro.py` (só pela API, sem abrir o banco) e
  `web/scripts/verificar-vales.mjs`.

## O que falta decidir (antes das próximas partes)

- **Excluir modelo:** hoje pode, porque não há vale emitido. Quando houver, só inativar.
- Emissão (valor, validade, quem compra e quem recebe), código aleatório e difícil de adivinhar, e
  saldo por lançamentos, com estorno em vez de apagar; a baixa exige login e trava o saldo.
- ⚠️ **O PDV não diz qual vale foi usado**, só a forma e o valor: a baixa é pelo código, no Botané,
  e o total do dia se confere com o PDV.
- ⚠️ **A receita pode contar em dobro** (a venda do vale e depois o consumo): existe o produto
  VALE-PRESENTE no PDV. Falta saber como a casa registra hoje e o que o contador orienta.
- Quantos vales já foram vendidos, onde estão anotados, e as regras de vencimento e reembolso.
