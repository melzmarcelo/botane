/**
 * Portal de Clientes ▸ Vales ▸ Cadastro: criar, enviar a arte, marcar e mover as informações,
 * gravar, imprimir a prova e excluir (migração 170).
 *
 * 🔑 Pedido do dono (01/12/2026), parte 1 dos vales. As regras são de
 * `api/tests/smoke_vales_cadastro.py`; aqui se confere a TELA.
 *
 *    node scripts/verificar-vales.mjs     (API na 9200 e o Next na 3100 de pé)
 *    BOTANE_API e BOTANE_WEB trocam os endereços.
 */
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
const MARCA = String(Date.now()).slice(-6);
const NOME = `Vale da tela ${MARCA}`;
let ok = 0;
const falhas = [];
const checar = (nome, cond, detalhe = "") => {
  if (cond) { ok++; console.log(`  ok   ${nome}`); }
  else { falhas.push(nome); console.log(`  FALHA ${nome} ${typeof detalhe === "string" ? detalhe : JSON.stringify(detalhe)}`); }
};

async function api(metodo, caminho, corpo, token) {
  const r = await fetch(API + caminho, {
    method: metodo,
    headers: { "Content-Type": "application/json", "X-Unidade": "1", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: corpo === undefined ? undefined : JSON.stringify(corpo),
  });
  const texto = await r.text();
  return { status: r.status, dados: texto ? JSON.parse(texto) : null };
}

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const { dados: parametros } = await api("GET", "/unidades/1/parametros", undefined, token);
if (!parametros.reservas_ligado) await api("PUT", "/unidades/1/parametros", { reservas_ligado: true }, token);

// A pasta fica dentro do projeto (D:), e sai no fim.
const pasta = await mkdtemp(path.join(import.meta.dirname, "_vales-"));
let id = null;
const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1400, height: 1000 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login");
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  // A arte de teste: 1200 × 800, desenhada pelo próprio navegador.
  const arte = path.join(pasta, "arte.png");
  await writeFile(arte, Buffer.from(await p.evaluate(() => {
    const c = document.createElement("canvas");
    c.width = 1200; c.height = 800;
    const x = c.getContext("2d");
    x.fillStyle = "#f6ebdf";
    x.fillRect(0, 0, 1200, 800);
    return c.toDataURL("image/png").split(",")[1];
  }), "base64"));

  console.log("1. criar, pelo menu");
  await p.goto(`${WEB}/vales`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#novo-vale", { timeout: 30000 });
  checar("o menu tem Vales ▸ Cadastro", !!(await p.$('a[href="/vales"]')));
  await p.click("#novo-vale");
  await p.waitForSelector("#vale-nome");
  await p.type("#vale-nome", NOME);
  await p.click("#criar-vale");
  await p.waitForFunction(() => /\/vales\/\d+$/.test(location.pathname), { timeout: 30000 });
  id = Number(p.url().split("/").pop());
  await p.waitForSelector('[data-marcar="VALOR"]', { timeout: 30000 });
  checar("criar abre o vale para montar a arte", id > 0);
  checar("sem imagem, a prova fica desligada", await p.$eval("#imprimir-prova", (b) => b.disabled));
  checar("as seis informações (com a data de emissão), 'Quem presenteia' e 'Quem irá receber'",
    (await p.$$("[data-marcar]")).length === 6 && !!(await p.$('[data-marcar="EMISSAO"]'))
      && await p.evaluate(() => /Quem presenteia/.test(document.body.innerText) && /Quem irá receber/.test(document.body.innerText)));

  console.log("\n2. a imagem e as informações");
  await p.click('[data-marcar="VALOR"]'); // marcada antes do envio: não pode se perder
  await (await p.$("#imagem-do-vale")).uploadFile(arte);
  await p.waitForSelector("#arte-do-vale img", { timeout: 30000 });
  await p.waitForSelector('#arte-do-vale [data-campo="VALOR"]', { timeout: 10000 }).catch(() => {});
  checar("enviar a imagem não perde o que ainda não foi gravado", !!(await p.$('#arte-do-vale [data-campo="VALOR"]')));
  checar("a arte aparece na proporção da imagem (3 por 2)",
    await p.$eval("#arte-do-vale", (e) => Math.abs(e.clientWidth / e.clientHeight - 1.5) < 0.02));
  await p.click('[data-marcar="PARA"]');
  await p.waitForSelector('#arte-do-vale [data-campo="PARA"]');
  checar("os textos na arte são de exemplo", await p.$eval('#arte-do-vale [data-campo="PARA"]', (e) => /exemplo/.test(e.textContent)));

  console.log("\n3. mover");
  const onde = (campo) => p.$eval(`#arte-do-vale [data-campo="${campo}"]`, (e) => ({ x: parseFloat(e.style.left), y: parseFloat(e.style.top) }));
  // ⚠️ A tela redesenha DEPOIS do evento: ler a posição logo em seguida podia pegar a antiga (a
  // seta do teclado falhou uma vez assim). Espera duas leituras iguais, com 150 ms entre elas.
  const parado = async (campo) => {
    let a = await onde(campo);
    for (let i = 0; i < 20; i++) {
      await new Promise((r) => setTimeout(r, 150));
      const b = await onde(campo);
      if (a.x === b.x && a.y === b.y) return b;
      a = b;
    }
    return a;
  };
  const caixa = async (campo) => {
    await p.$eval(`#arte-do-vale [data-campo="${campo}"]`, (e) => e.scrollIntoView({ block: "center" }));
    return (await p.$(`#arte-do-vale [data-campo="${campo}"]`)).boundingBox();
  };
  const antes = await onde("VALOR");
  let b = await caixa("VALOR");
  await p.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
  await p.mouse.down();
  await p.mouse.move(b.x + b.width / 2 + 60, b.y + b.height / 2 + 80, { steps: 8 });
  await p.mouse.up();
  const arrastado = await parado("VALOR");
  checar("arrastar move para a direita e para baixo", arrastado.x > antes.x + 2 && arrastado.y > antes.y + 5, { antes, arrastado });
  await p.focus('#arte-do-vale [data-campo="VALOR"]');
  await p.keyboard.press("ArrowLeft");
  const setado = await parado("VALOR");
  checar("a seta do teclado move meio ponto", Math.abs(arrastado.x - 0.5 - setado.x) < 0.02, { arrastado, setado });
  b = await caixa("VALOR");
  await p.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
  await p.mouse.down();
  await p.mouse.move(b.x + 3000, b.y + 3000, { steps: 5 });
  await p.mouse.up();
  await parado("VALOR");
  checar("arrastar para fora para na borda da imagem", await p.evaluate(() => {
    const q = document.querySelector("#arte-do-vale").getBoundingClientRect();
    const c = document.querySelector('#arte-do-vale [data-campo="VALOR"]').getBoundingClientRect();
    return c.right <= q.right + 1 && c.bottom <= q.bottom + 1;
  }));

  console.log("\n4. o texto que não cabe encolhe");
  await p.focus('#arte-do-vale [data-campo="PARA"]');
  await p.waitForSelector("#campo-largura");
  // 173: a posição também em número (pedido do dono, 02/12/2026).
  // ⚠️ Em campo de número, o clique triplo não seleciona: Ctrl+A, e digitar por cima.
  for (const [id, valor] of [["#campo-x", "10"], ["#campo-y", "12"]]) {
    await p.focus(id);
    await p.keyboard.down("Control"); await p.keyboard.press("KeyA"); await p.keyboard.up("Control");
    await p.type(id, valor);
  }
  const digitado = await onde("PARA");
  checar("a posição digitada em número move a informação",
    Math.abs(digitado.x - 10) < 0.01 && Math.abs(digitado.y - 12) < 0.01, digitado);
  const letra =() => p.$eval('#arte-do-vale [data-campo="PARA"] [data-texto]', (e) => parseFloat(getComputedStyle(e).fontSize));
  const letraAntes = await letra();
  await p.focus("#campo-largura");
  await p.keyboard.press("Home");
  await p.waitForFunction((t) => parseFloat(getComputedStyle(document.querySelector('#arte-do-vale [data-campo="PARA"] [data-texto]')).fontSize) < t / 2,
                          { timeout: 5000 }, letraAntes).catch(() => {});
  checar("no menor espaço, a letra diminui", (await letra()) < letraAntes / 2, { letraAntes, agora: await letra() });

  console.log("\n4b. as cores (pedido do dono, 03/12/2026)");
  const corDe = (campo) => p.$eval(`#arte-do-vale [data-campo="${campo}"] [data-texto]`, (e) => getComputedStyle(e).color);
  checar("cada informação marcada tem a cor na própria linha da lista",
    !!(await p.$('[data-cor="VALOR"]')) && !!(await p.$('[data-cor="PARA"]')));
  await p.$eval('[data-cor-rapida="#8C2F39"]', (x) => x.click());
  await p.waitForFunction(() => getComputedStyle(document.querySelector('#arte-do-vale [data-campo="PARA"] [data-texto]')).color === "rgb(140, 47, 57)",
                          { timeout: 5000 }).catch(() => {});
  checar("a cor rápida pinta a informação na arte", (await corDe("PARA")) === "rgb(140, 47, 57)", await corDe("PARA"));
  await p.focus("#campo-cor-codigo");
  await p.keyboard.down("Control"); await p.keyboard.press("KeyA"); await p.keyboard.up("Control");
  await p.type("#campo-cor-codigo", "2f6b4f");
  await p.waitForFunction(() => getComputedStyle(document.querySelector('#arte-do-vale [data-campo="PARA"] [data-texto]')).color === "rgb(47, 107, 79)",
                          { timeout: 5000 }).catch(() => {});
  checar("o código digitado (sem o #) também pinta", (await corDe("PARA")) === "rgb(47, 107, 79)", await corDe("PARA"));
  checar("a amostra da linha acompanha", (await p.$eval('[data-cor="PARA"]', (e) => e.value.toLowerCase())) === "#2f6b4f");
  await p.$eval("#cor-em-todas", (x) => x.click());
  await p.waitForFunction(() => getComputedStyle(document.querySelector('#arte-do-vale [data-campo="VALOR"] [data-texto]')).color === "rgb(47, 107, 79)",
                          { timeout: 5000 }).catch(() => {});
  checar("Usar esta cor em todas pinta o Valor também", (await corDe("VALOR")) === "rgb(47, 107, 79)", await corDe("VALOR"));

  console.log("\n5. gravar, reabrir e imprimir a prova");
  const naTela = await parado("VALOR");
  await p.$eval("#gravar-vale", (x) => x.click());
  await p.waitForFunction(() => /Vale gravado/.test(document.body.innerText), { timeout: 15000 }).catch(() => {});
  const { dados: gravado } = await api("GET", `/vales/modelos/${id}`, undefined, token);
  const v = gravado.campos.find((c) => c.campo === "VALOR");
  checar("grava as duas informações na posição da tela",
    gravado.campos.length === 2 && Math.abs(v.x - naTela.x) < 0.02 && Math.abs(v.y - naTela.y) < 0.02, { v, naTela });
  checar("e grava a cor das duas", gravado.campos.every((c) => c.cor.toUpperCase() === "#2F6B4F"),
    gravado.campos.map((c) => c.cor));
  checar("e o botão de gravar desliga", await p.$eval("#gravar-vale", (x) => x.disabled));
  await p.reload({ waitUntil: "networkidle2" });
  await p.waitForSelector('#arte-do-vale [data-campo="VALOR"]', { timeout: 30000 });
  const reaberto = await onde("VALOR");
  checar("reaberto, está no mesmo lugar", Math.abs(reaberto.x - naTela.x) < 0.02 && Math.abs(reaberto.y - naTela.y) < 0.02, reaberto);
  const resposta = p.waitForResponse((r) => r.url().includes(`/vales/modelos/${id}/prova.pdf`) && r.request().method() === "GET",
                                     { timeout: 20000 }).catch(() => null);
  await p.$eval("#imprimir-prova", (x) => x.click());
  const prova = await resposta;
  checar("Imprimir prova pede o PDF", prova?.status() === 200 && (prova.headers()["content-type"] ?? "").includes("pdf"), prova?.status());
  await p.bringToFront();

  console.log("\n5b. texto livre e a máscara do código (03/12/2026)");
  await p.$eval("#mais-texto-livre", (x) => x.click());
  await p.waitForSelector('[data-texto-livre="TEXTO1"]', { timeout: 5000 }).catch(() => {});
  checar("'+ texto livre' acrescenta um texto na lista", !!(await p.$('[data-texto-livre="TEXTO1"]')));
  await p.waitForSelector("#campo-texto", { timeout: 5000 });
  await p.focus("#campo-texto");
  await p.keyboard.down("Control"); await p.keyboard.press("KeyA"); await p.keyboard.up("Control");
  await p.type("#campo-texto", "Usar até:");
  await p.waitForFunction(() => document.querySelector('#arte-do-vale [data-campo="TEXTO1"]')?.textContent.includes("Usar até:"),
                          { timeout: 5000 }).catch(() => {});
  checar("o texto aparece na arte como foi escrito",
    await p.evaluate(() => !!document.querySelector('#arte-do-vale [data-campo="TEXTO1"]')?.textContent.includes("Usar até:")));
  await p.focus("#vale-mascara");
  await p.keyboard.down("Control"); await p.keyboard.press("KeyA"); await p.keyboard.up("Control");
  await p.type("#vale-mascara", "xx");
  checar("máscara curta avisa (menos de 6 posições)",
    await p.$eval("#vale-mascara-exemplo", (e) => /de 6 a 20/.test(e.textContent)));
  await p.focus("#vale-mascara");
  await p.keyboard.down("Control"); await p.keyboard.press("KeyA"); await p.keyboard.up("Control");
  await p.type("#vale-mascara", "bot-9999-xxxx");
  checar("a máscara vira maiúscula e mostra um exemplo",
    (await p.$eval("#vale-mascara", (e) => e.value)) === "BOT-9999-XXXX"
      && /^Exemplo: BOT-\d{4}-[A-Z0-9]{4}/.test(await p.$eval("#vale-mascara-exemplo", (e) => e.textContent.trim())));
  await p.$eval("#gravar-vale", (x) => x.click());
  await p.waitForFunction(() => /Vale gravado/.test(document.body.innerText), { timeout: 15000 }).catch(() => {});
  const { dados: comTexto } = await api("GET", `/vales/modelos/${id}`, undefined, token);
  checar("grava a máscara e o texto livre",
    comTexto.codigo_mascara === "BOT-9999-XXXX" && comTexto.campos.some((c) => c.campo === "TEXTO1" && c.texto === "Usar até:"),
    { mascara: comTexto.codigo_mascara, campos: comTexto.campos.map((c) => c.campo) });

  console.log("\n6. no celular, e a exclusão");
  await p.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
  await p.reload({ waitUntil: "networkidle2" });
  await p.waitForSelector('#arte-do-vale [data-campo="VALOR"]', { timeout: 30000 });
  checar("a tela não rola para o lado",
    await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
  await p.setViewport({ width: 1400, height: 1000 });
  await p.goto(`${WEB}/vales`, { waitUntil: "networkidle2" });
  // ⚠️ A lista é paginada: só confere o cartão quando ele está na página aberta.
  await p.waitForSelector("[data-vale]", { timeout: 30000 });
  checar("a lista mostra os vales em cartões", (await p.$$("[data-vale]")).length > 0);
  await p.goto(`${WEB}/vales/${id}`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#excluir-vale", { timeout: 30000 });
  await p.$eval("#excluir-vale", (x) => x.click());
  await p.waitForFunction(() => [...document.querySelectorAll("button")].some((x) => x.textContent.trim() === "Excluir"), { timeout: 10000 });
  await p.evaluate(() => [...document.querySelectorAll("button")].find((x) => x.textContent.trim() === "Excluir").click());
  await p.waitForFunction(() => location.pathname === "/vales", { timeout: 15000 }).catch(() => {});
  const { status } = await api("GET", `/vales/modelos/${id}`, undefined, token);
  checar("excluir pede confirmação, apaga e volta para a lista", status === 404, status);
  if (status === 404) id = null;
  checar("nenhum erro de JavaScript", !erros.length, erros);
} finally {
  await navegador.close();
  if (id) await api("DELETE", `/vales/modelos/${id}`, undefined, token);
  if (!parametros.reservas_ligado) await api("PUT", "/unidades/1/parametros", { reservas_ligado: false }, token);
  await rm(pasta, { recursive: true, force: true });
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
