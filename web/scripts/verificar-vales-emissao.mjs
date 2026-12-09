/**
 * Portal de Clientes ▸ Vales ▸ Emissão: emitir pela tela, confirmar o pagamento, imprimir,
 * cancelar, filtrar e o celular (migração 171); o PDV com cupom, o código para escrever à mão e
 * os cartões em branco (173).
 *
 * 🔑 Pedido do dono (01/12/2026), parte 2 dos vales. As regras são de
 * `api/tests/smoke_vales_emissao.py`; aqui se confere a TELA.
 * ⚠️ Vale emitido não se apaga pelo sistema: a limpeza é por SQL (o `get_cursor` da API, que lê o
 * `api/.env`), e só apaga os vales do modelo criado nesta rodada.
 *
 *    node scripts/verificar-vales-emissao.mjs     (API na 9200 e o Next na 3100 de pé)
 *    BOTANE_API e BOTANE_WEB trocam os endereços.
 */
import { execFileSync } from "node:child_process";
import path from "node:path";
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
const MARCA = String(Date.now()).slice(-6);
const NOME = `Vale emissao ${MARCA}`;
const QUEM = `Ana tela ${MARCA}`;
let ok = 0;
const falhas = [];
const checar = (nome, cond, detalhe = "") => {
  if (cond) { ok++; console.log(`  ok   ${nome}`); }
  else { falhas.push(nome); console.log(`  FALHA ${nome} ${typeof detalhe === "string" ? detalhe : JSON.stringify(detalhe)}`); }
};

async function api(metodo, caminho, corpo, token, bruto) {
  const r = await fetch(API + caminho, {
    method: metodo,
    headers: { ...(bruto ? {} : { "Content-Type": "application/json" }), "X-Unidade": "1",
               ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: bruto ?? (corpo === undefined ? undefined : JSON.stringify(corpo)),
  });
  const texto = await r.text();
  let dados = null;
  try { dados = texto ? JSON.parse(texto) : null; } catch { dados = texto.slice(0, 200); }
  return { status: r.status, dados };
}

/**
 * Apaga, por SQL, os vales do modelo desta rodada (o sistema não apaga vale emitido).
 * ⚠️ Pelo modelo, não pelo nome: quem presenteia é opcional, e o modelo nasce e morre nesta rodada.
 */
function apagarVales(idModelo) {
  const pastaApi = path.join(import.meta.dirname, "..", "..", "api");
  execFileSync("python", ["-c",
    "import sys; from database import get_cursor\n"
    + "with get_cursor() as cur: cur.execute('DELETE FROM vales WHERE id_modelo = %s', (int(sys.argv[1]),))",
    String(idModelo)], { cwd: pastaApi, stdio: "inherit" });
}

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const { dados: parametros } = await api("GET", "/unidades/1/parametros", undefined, token);
if (!parametros.reservas_ligado) await api("PUT", "/unidades/1/parametros", { reservas_ligado: true }, token);

// O modelo pronto para emitir: em vigência, com valores, imagem e o Código na arte.
const ontem = new Date(Date.now() - 86400000).toISOString().slice(0, 10);
const { status: stModelo, dados: modelo } = await api("POST", "/vales/modelos", {
  nome: NOME, vigencia_de: ontem, vigencia_ate: null, valores: [50, 100], validade_meses: 6,
  campos: [{ campo: "VALOR", x: 25, y: 10, largura: 50, tamanho: 8 },
           { campo: "CODIGO", x: 25, y: 60, largura: 50, tamanho: 6 }],
}, token);
if (stModelo !== 201) { console.log("não criou o modelo:", stModelo, modelo); process.exit(1); }

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1400, height: 1000 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login");
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  // A imagem, enviada pela API: desenhada pelo próprio navegador (1200 × 800).
  const png = Buffer.from(await p.evaluate(() => {
    const c = document.createElement("canvas");
    c.width = 1200; c.height = 800;
    const x = c.getContext("2d");
    x.fillStyle = "#f6ebdf";
    x.fillRect(0, 0, 1200, 800);
    return c.toDataURL("image/png").split(",")[1];
  }), "base64");
  const form = new FormData();
  form.append("arquivo", new Blob([png], { type: "image/png" }), "arte.png");
  const { status: stImagem } = await api("POST", `/vales/modelos/${modelo.id}/imagem`, undefined, token, form);
  checar("o modelo de teste fica pronto (imagem enviada)", stImagem === 200, stImagem);

  const cartao = (situacao) => `[data-emitido][data-situacao="${situacao}"]`;
  const clicarBotao = (texto) => p.evaluate((t) => {
    const b = [...document.querySelectorAll("button")].find((x) => x.textContent.trim() === t);
    if (b) b.click();
  }, texto);
  const buscar = async (texto) => {
    await p.$eval("#filtro-busca", (e) => { e.value = ""; });
    await p.click("#filtro-busca", { clickCount: 3 });
    await p.keyboard.press("Backspace");
    if (texto) await p.type("#filtro-busca", texto);
    await new Promise((r) => setTimeout(r, 900));
  };

  console.log("1. a tela e o menu");
  await p.goto(`${WEB}/vales/emissao`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#emitir-vale", { timeout: 30000 });
  checar("o menu tem Vales ▸ Emissão", !!(await p.$('a[href="/vales/emissao"]')));
  await buscar(QUEM);
  await p.waitForFunction(() => /Nenhum vale com esse filtro/.test(document.body.innerText), { timeout: 10000 }).catch(() => {});
  checar("antes de emitir, a busca não acha nada", !(await p.$("[data-emitido]")));

  console.log("\n2. emitir");
  await p.click("#emitir-vale");
  await p.waitForSelector("#emitir-modelo", { timeout: 15000 });
  checar("sem modelo e valor, Emitir fica desligado", await p.$eval("#emitir-gravar", (b) => b.disabled));
  checar("o modelo de teste aparece entre os prontos",
    await p.$eval("#emitir-modelo", (s, id) => [...s.options].some((o) => o.value === String(id)), modelo.id));
  await p.select("#emitir-modelo", String(modelo.id));
  await p.waitForSelector("[data-valor]");
  checar("os valores são só os da lista do modelo",
    JSON.stringify(await p.$$eval("[data-valor]", (l) => l.map((b) => Number(b.dataset.valor)))) === "[50,100]");
  checar("e a dica diz a validade em meses", await p.evaluate(() => /Vale por 6 meses/.test(document.body.innerText)));
  await p.click('[data-valor="100"]');
  await p.type("#emitir-presenteia", QUEM);
  await p.type("#emitir-recebe", "Beto");
  await p.type("#emitir-telefone", "(47) 99910-5033");
  // 🔑 199 (08/12/2026): a escolha do cartão é obrigatória no balcão.
  checar("sem escolher o cartão, Emitir fica desligado", await p.$eval("#emitir-gravar", (b) => b.disabled));
  await p.click('#emitir-cartao [data-cartao="FISICO"]');
  checar("com tudo preenchido, Emitir liga", !(await p.$eval("#emitir-gravar", (b) => b.disabled)));
  await p.click("#emitir-gravar");
  await p.waitForFunction(() => /Vale emitido/.test(document.body.innerText), { timeout: 15000 }).catch(() => {});
  await p.waitForSelector(cartao("AGUARDANDO"), { timeout: 15000 }).catch(() => {});
  const aguardando = await p.$(cartao("AGUARDANDO"));
  checar("o vale aparece aguardando pagamento", !!aguardando);
  // 🔑 (09/12/2026, pedido do dono) A forma de envio na capa do vale, e o filtro por ela.
  checar("a capa mostra a forma de envio (cartão físico)",
    !!aguardando && await aguardando.$eval("[data-forma-envio]", (e) => e.dataset.formaEnvio === "FISICO"
      && /Cartão físico/.test(e.innerText)).catch(() => false));
  await p.select("#filtro-cartao", "ONLINE");
  await p.waitForFunction(() => /Nenhum vale com esse filtro/.test(document.body.innerText), { timeout: 10000 }).catch(() => {});
  checar("o filtro Cartão: online esconde o vale físico", !(await p.$("[data-emitido]")));
  await p.select("#filtro-cartao", "FISICO");
  await p.waitForSelector(cartao("AGUARDANDO"), { timeout: 10000 }).catch(() => {});
  checar("e Cartão: físico mostra de novo", !!(await p.$(cartao("AGUARDANDO"))));
  await p.select("#filtro-cartao", "");
  await new Promise((r) => setTimeout(r, 900));
  checar("sem código e sem Imprimir antes do pagamento",
    !!aguardando && await aguardando.evaluate((e) => !/Código terminado/.test(e.innerText) && !e.querySelector('[data-acao="imprimir"]')));

  // 🔑 (08/12/2026, pedido do dono) O lembrete do pagamento, à mão, pelo WhatsApp do celular da loja.
  console.log("\n2b. cobrar o pagamento (não automático)");
  await p.evaluate(() => { window.__abriu = []; window.open = (u) => { window.__abriu.push(String(u)); return null; }; });
  checar("o vale aguardando oferece 'Cobrar o pagamento'", !!(await p.$(`${cartao("AGUARDANDO")} [data-acao="cobrar"]`)));
  await p.click(`${cartao("AGUARDANDO")} [data-acao="cobrar"]`);
  await p.waitForSelector("#cobrar-texto", { timeout: 15000 }).catch(() => {});
  const textoCobranca = await p.$eval("#cobrar-texto", (e) => e.value).catch(() => "");
  checar("a janela traz o telefone do vale e o texto pedindo o comprovante",
    await p.$eval("#cobrar-telefone", (e) => e.value).catch(() => "") === "(47) 99910-5033"
      && /pendente de pagamento/.test(textoCobranca) && /comprovante/.test(textoCobranca) && /R\$\s?100,00/.test(textoCobranca),
    textoCobranca);
  await p.click("#cobrar-abrir");
  await p.waitForFunction(() => /Conversa aberta no WhatsApp/.test(document.body.innerText), { timeout: 10000 }).catch(() => {});
  const abriuCobranca = await p.evaluate(() => window.__abriu);
  checar("abre a conversa do cliente com o texto e fecha a janela",
    abriuCobranca.length === 1 && abriuCobranca[0].startsWith("https://wa.me/5547999105033?text=")
      && decodeURIComponent(abriuCobranca[0]).includes("pendente de pagamento") && !(await p.$("#cobrar-texto")), abriuCobranca);

  console.log("\n3. confirmar o pagamento");
  await p.click(`${cartao("AGUARDANDO")} [data-acao="confirmar"]`);
  await p.waitForSelector("#confirmar-forma", { timeout: 10000 });
  checar("sem a forma, Confirmar fica desligado", await p.$eval("#confirmar-gravar", (b) => b.disabled));
  await p.select("#confirmar-forma", "PIX");
  const campoPago = "#confirmar-pago input";
  // ⚠️ O CampoMoeda cresce pela direita e prende o cursor no fim: selecionar tudo não apaga.
  // Limpa-se de trás para a frente, um algarismo por vez.
  const digitarPago = async (texto) => {
    await p.focus(campoPago);
    for (let i = 0; i < 14; i++) await p.keyboard.press("Backspace");
    await p.type(campoPago, texto);
  };
  await digitarPago("150,00");
  checar("pago maior que o vale desliga o botão", await p.$eval("#confirmar-gravar", (b) => b.disabled),
         await p.$eval(campoPago, (e) => e.value));
  await digitarPago("90,00");
  checar("pago menor (promoção) libera", !(await p.$eval("#confirmar-gravar", (b) => b.disabled)),
         await p.$eval(campoPago, (e) => e.value));
  await p.click("#confirmar-gravar");
  await p.waitForFunction(() => /Pagamento confirmado/.test(document.body.innerText), { timeout: 15000 }).catch(() => {});
  await p.waitForSelector(cartao("ATIVO"), { timeout: 15000 }).catch(() => {});
  const ativo = await p.$(cartao("ATIVO"));
  const textoAtivo = ativo ? await ativo.evaluate((e) => e.innerText) : "";
  const fim = /Código terminado em\s+([A-Z0-9]{4})/.exec(textoAtivo)?.[1];
  checar("pago: mostra só os 4 últimos do código", !!fim, textoAtivo);
  checar("com o valor pago, a forma e quem confirmou", /R\$\s?90,00/.test(textoAtivo) && /Pix/.test(textoAtivo), textoAtivo);
  const { dados: lista } = await api("GET", `/vales/emissoes?busca=${encodeURIComponent(QUEM)}`, undefined, token);
  const vale = lista?.[0]; // a lista vem pura; o total vai no cabeçalho X-Total
  const validade = new Date(); validade.setMonth(validade.getMonth() + 6);
  checar("a validade é 6 meses depois da confirmação",
    vale?.validade && Math.abs(new Date(vale.validade + "T12:00") - validade) < 3 * 86400000, vale?.validade);
  checar("a página nunca recebe o código inteiro",
    !(await p.evaluate(() => /[2-9A-HJ-KM-NP-Z]{4}-[2-9A-HJ-KM-NP-Z]{4}-[2-9A-HJ-KM-NP-Z]{4}/.test(document.documentElement.outerHTML))));

  console.log("\n4. imprimir");
  const resposta = p.waitForResponse((r) => /\/vales\/emissoes\/\d+\/vale\.pdf/.test(r.url()) && r.request().method() === "GET",
                                     { timeout: 20000 }).catch(() => null);
  await p.click(`${cartao("ATIVO")} [data-acao="imprimir"]`);
  const pdf = await resposta;
  checar("Imprimir pede o PDF", pdf?.status() === 200 && (pdf.headers()["content-type"] ?? "").includes("pdf"), pdf?.status());
  checar("sem cache", /no-store/.test(pdf?.headers()["cache-control"] ?? ""), pdf?.headers()["cache-control"]);
  await p.bringToFront();
  checar("pago não tem Cancelar", !(await p.$(`${cartao("ATIVO")} [data-acao="cancelar"]`)));

  console.log("\n4b. ver o código, para escrever no cartão à mão");
  await p.click(`${cartao("ATIVO")} [data-acao="ver-codigo"]`);
  await p.waitForSelector("#codigo-completo", { timeout: 10000 }).catch(() => {});
  const inteiro = await p.$eval("#codigo-completo", (e) => e.textContent.trim()).catch(() => "");
  checar("Ver código mostra o código inteiro, que termina no fim da lista",
    /^[2-9A-HJ-KM-NP-Z]{4}-[2-9A-HJ-KM-NP-Z]{4}-[2-9A-HJ-KM-NP-Z]{4}$/.test(inteiro) && inteiro.endsWith(fim), { inteiro, fim });
  await clicarBotao("Fechar");
  await p.waitForFunction(() => !document.querySelector("#codigo-completo"), { timeout: 5000 }).catch(() => {});
  checar("fechado, o código sai da página", !(await p.$("#codigo-completo")));

  console.log("\n4c. enviar pelo WhatsApp do celular da loja (aqui, o caminho do computador)");
  checar("o cartão mostra o WhatsApp e que ainda não foi enviado",
    await p.$eval(`${cartao("ATIVO")} [data-envio]`, (e) => /\(47\) 99910-5033/.test(e.innerText) && /ainda não enviado/.test(e.innerText))
      .catch(() => false));
  // ⚠️ A conversa abriria o wa.me de verdade: aqui o window.open só anota o endereço.
  await p.evaluate(() => { window.__abriu = []; window.open = (u) => { window.__abriu.push(String(u)); return null; }; });
  await p.click(`${cartao("ATIVO")} [data-acao="whatsapp"]`);
  await p.waitForSelector("#whatsapp-texto", { timeout: 10000 });
  checar("a janela já traz o telefone do vale e a mensagem com o valor e o 'Usar até'",
    await p.$eval("#whatsapp-telefone", (e) => e.value) === "(47) 99910-5033"
      && /R\$\s?100,00/.test(await p.$eval("#whatsapp-texto", (e) => e.value))
      && /Usar até \d{2}\/\d{2}\/\d{4}/.test(await p.$eval("#whatsapp-texto", (e) => e.value)));
  await p.waitForFunction(() => !document.querySelector("#whatsapp-abrir")?.disabled, { timeout: 15000 }).catch(() => {});
  await p.click("#whatsapp-abrir");
  await p.waitForSelector("#whatsapp-marcar", { timeout: 5000 }).catch(() => {});
  const abriu = await p.evaluate(() => window.__abriu);
  checar("abre a conversa do cliente com o texto", abriu.length === 1 && abriu[0].startsWith("https://wa.me/5547999105033?text=")
    && decodeURIComponent(abriu[0]).includes("vale-presente Botané"), abriu);
  checar("e pede para marcar como enviado depois de anexar", !!(await p.$("#whatsapp-marcar")));
  await p.click("#whatsapp-marcar");
  await p.waitForFunction(() => /Envio registrado/.test(document.body.innerText), { timeout: 15000 }).catch(() => {});
  await p.waitForFunction(() => /enviado pelo WhatsApp em/.test(document.querySelector('[data-situacao="ATIVO"] [data-envio]')?.innerText ?? ""),
                          { timeout: 15000 }).catch(() => {});
  checar("o cartão registra o envio e o botão vira 'Enviar de novo'",
    await p.$eval(`${cartao("ATIVO")} [data-envio]`, (e) => /enviado pelo WhatsApp em/.test(e.innerText)).catch(() => false)
      && await p.$eval(`${cartao("ATIVO")} [data-acao="whatsapp"]`, (b) => b.textContent.trim()) === "Enviar de novo");

  console.log("\n5. cancelar um segundo vale");
  await p.click("#emitir-vale");
  await p.waitForSelector("#emitir-modelo", { timeout: 15000 });
  await p.select("#emitir-modelo", String(modelo.id));
  await p.waitForSelector('[data-valor="50"]');
  await p.click('[data-valor="50"]');
  await p.type("#emitir-presenteia", `${QUEM} dois`);
  await p.click('#emitir-cartao [data-cartao="ONLINE"]');
  await p.click("#emitir-gravar");
  await p.waitForSelector(cartao("AGUARDANDO"), { timeout: 15000 });
  await p.click(`${cartao("AGUARDANDO")} [data-acao="cancelar"]`);
  await p.waitForSelector("#cancelar-motivo", { timeout: 10000 });
  await p.type("#cancelar-motivo", "cliente desistiu");
  await p.click("#cancelar-gravar");
  await p.waitForSelector(cartao("CANCELADO"), { timeout: 15000 }).catch(() => {});
  const cancelado = await p.$(cartao("CANCELADO"));
  checar("fica na lista como cancelado, com o motivo",
    !!cancelado && await cancelado.evaluate((e) => /cliente desistiu/.test(e.innerText) && !e.querySelector("[data-acao]")));

  console.log("\n5b. vendido no PDV, com o cupom");
  await p.click("#emitir-vale");
  await p.waitForSelector("#emitir-modelo", { timeout: 15000 });
  await p.select("#emitir-modelo", String(modelo.id));
  await p.waitForSelector('[data-valor="50"]');
  await p.click('[data-valor="50"]');
  // No balcão, sem quem presenteia (opcional desde 02/12/2026); quem recebe deixa a busca achar.
  await p.click('#emitir-cartao [data-cartao="ONLINE"]');
  checar("Emitir liga sem quem presenteia", !(await p.$eval("#emitir-gravar", (b) => b.disabled)));
  await p.type("#emitir-recebe", `${QUEM} balcao`);
  await p.click("#emitir-gravar");
  await p.waitForSelector(cartao("AGUARDANDO"), { timeout: 15000 });
  checar("o cartão diz que está sem nome de quem presenteia",
    await p.$eval(cartao("AGUARDANDO"), (e) => /Sem nome de quem presenteia/.test(e.innerText)));
  await p.click(`${cartao("AGUARDANDO")} [data-acao="confirmar"]`);
  await p.waitForSelector("#confirmar-forma", { timeout: 10000 });
  checar("o cupom só aparece com a forma PDV", !(await p.$("#confirmar-cupom")));
  await p.select("#confirmar-forma", "PDV");
  await p.waitForSelector("#confirmar-cupom", { timeout: 5000 }).catch(() => {});
  checar("com PDV, aparece o número do cupom, opcional",
    !!(await p.$("#confirmar-cupom")) && !(await p.$eval("#confirmar-gravar", (b) => b.disabled)));
  const CUPOM = `9${MARCA}`;
  await p.type("#confirmar-cupom", CUPOM);
  await p.click("#confirmar-gravar");
  const temCupom = (c) => [...document.querySelectorAll('[data-situacao="ATIVO"]')]
    .some((e) => /em PDV/.test(e.innerText) && e.innerText.includes(`cupom ${c}`));
  await p.waitForFunction(temCupom, { timeout: 15000 }, CUPOM).catch(() => {});
  checar("o cartão do vale diz PDV e o cupom", await p.evaluate(temCupom, CUPOM));
  await buscar(CUPOM);
  checar("a busca acha pelo cupom", (await p.$$("[data-emitido]")).length === 1);

  // O caminho do celular: o compartilhar do aparelho, simulado (o Chrome sem tela não tem).
  await p.evaluate(() => {
    window.__compartilhou = null;
    navigator.canShare = (d) => !!d?.files?.length;
    navigator.share = async (d) => { window.__compartilhou = { arquivo: d.files[0].name, tipo: d.files[0].type, texto: d.text }; };
  });
  await p.click(`${cartao("ATIVO")} [data-acao="whatsapp"]`);
  await p.waitForSelector("#whatsapp-compartilhar", { timeout: 15000 }).catch(() => {});
  checar("no celular, aparece 'Compartilhar no WhatsApp'", !!(await p.$("#whatsapp-compartilhar")));
  await p.click("#whatsapp-compartilhar").catch(() => {});
  await p.waitForFunction(() => /enviado pelo WhatsApp em/.test(document.querySelector('[data-situacao="ATIVO"] [data-envio]')?.innerText ?? ""),
                          { timeout: 15000 }).catch(() => {});
  const compartilhou = await p.evaluate(() => window.__compartilhou);
  checar("entrega o PDF do vale ao compartilhar e registra o envio",
    compartilhou?.arquivo === "vale-presente-botane.pdf" && compartilhou?.tipo === "application/pdf"
      && await p.$eval(`${cartao("ATIVO")} [data-envio]`, (e) => /enviado pelo WhatsApp em/.test(e.innerText)).catch(() => false),
    { compartilhou, janela: await p.evaluate(() => document.querySelector('[role="dialog"]')?.innerText ?? "(fechada)") });
  await buscar(QUEM);

  console.log("\n5c. imprimir cartões em branco");
  await p.click("#imprimir-cartoes");
  await p.waitForSelector("#cartoes-modelo", { timeout: 15000 });
  // ⚠️ Com UM modelo pronto, a janela já o escolhe (e o Imprimir liga); com vários, espera a escolha.
  // Depende da base: na de testes dos vales havia dois, na principal só o desta rodada.
  await p.waitForFunction(() => document.querySelectorAll("#cartoes-modelo option").length > 1, { timeout: 10000 }).catch(() => {});
  const opcoesDoModelo = await p.$$eval("#cartoes-modelo option", (os) => os.filter((o) => o.value).length);
  checar(opcoesDoModelo === 1 ? "com um modelo só, ele já vem escolhido" : "sem modelo escolhido, Imprimir fica desligado",
    opcoesDoModelo === 1
      ? await p.$eval("#cartoes-modelo", (s, id) => s.value === String(id), modelo.id)
      : await p.$eval("#cartoes-imprimir", (b) => b.disabled),
    { opcoesDoModelo });
  await p.select("#cartoes-modelo", String(modelo.id));
  await p.waitForSelector("[data-cartao-valor]");
  checar("o valor pode ficar em branco ou ser um da lista",
    JSON.stringify(await p.$$eval("[data-cartao-valor]", (l) => l.map((b) => Number(b.dataset.cartaoValor)))) === "[0,50,100]");
  await p.click('[data-cartao-valor="50"]');
  // ⚠️ Em campo de número, o clique triplo não seleciona: Ctrl+A, e digitar por cima.
  await p.focus("#cartoes-quantidade");
  await p.keyboard.down("Control"); await p.keyboard.press("KeyA"); await p.keyboard.up("Control");
  await p.type("#cartoes-quantidade", "3");
  const cartoes = p.waitForResponse((r) => r.url().includes(`/vales/emissoes/modelos/${modelo.id}/cartoes.pdf`),
                                    { timeout: 20000 }).catch(() => null);
  await p.click("#cartoes-imprimir");
  const pdfCartoes = await cartoes;
  const urlCartoes = pdfCartoes?.url() ?? "";
  checar("Imprimir pede o PDF dos cartões, com a quantidade, o valor e a folha",
    pdfCartoes?.status() === 200 && urlCartoes.includes("quantidade=3") && urlCartoes.includes("valor=50")
      && urlCartoes.includes("folha=A4"), [pdfCartoes?.status(), urlCartoes]);
  await p.bringToFront();
  await clicarBotao("Voltar");

  console.log("\n6. os filtros");
  await p.select("#filtro-situacao", "ATIVO");
  await new Promise((r) => setTimeout(r, 900));
  checar("Situação = pago mostra só os pagos",
    JSON.stringify(await p.$$eval("[data-emitido]", (l) => l.map((e) => e.dataset.situacao))) === '["ATIVO","ATIVO"]');
  await p.select("#filtro-situacao", "");
  await new Promise((r) => setTimeout(r, 900));
  checar("Todas mostra os três", (await p.$$("[data-emitido]")).length === 3);

  console.log("\n7. no celular");
  await p.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
  await p.reload({ waitUntil: "networkidle2" });
  await p.waitForSelector("#emitir-vale", { timeout: 30000 });
  checar("a tela não rola para o lado", await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
  await p.click("#emitir-vale");
  await p.waitForSelector("#emitir-modelo", { timeout: 15000 });
  checar("a janela de emitir cabe na tela", await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
  checar("nenhum erro de JavaScript", !erros.length, erros);
} finally {
  await navegador.close();
  try { apagarVales(modelo.id); } catch (e) { console.log("limpeza dos vales falhou:", String(e)); }
  const { status } = await api("DELETE", `/vales/modelos/${modelo.id}`, undefined, token);
  if (status >= 300) console.log("o modelo de teste não saiu:", status);
  if (!parametros.reservas_ligado) await api("PUT", "/unidades/1/parametros", { reservas_ligado: false }, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
