/**
 * Entrar com NOME DE USUÁRIO (migração 203, 10/12/2026, pedido do dono): a tela de login pede "Usuário", o
 * administrador troca o usuário em Administrativo ▸ Usuários, e a pessoa entra com o novo.
 * A regra do servidor está em `smoke_usuario_login.py`.
 *
 *    node scripts/verificar-usuario-login.mjs     (API na 9200 e o Next na 3100 de pé)
 */
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
const MARCA = String(Date.now()).slice(-6);
const SENHA = "usuariotela12345";
let ok = 0;
const falhas = [];
const checar = (nome, cond, detalhe = "") => {
  if (cond) { ok++; console.log(`  ok   ${nome}`); }
  else { falhas.push(nome); console.log(`  FALHA ${nome} ${typeof detalhe === "string" ? detalhe : JSON.stringify(detalhe)}`); }
};

async function api(metodo, caminho, corpo, token) {
  const r = await fetch(API + caminho, {
    method: metodo,
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: corpo === undefined ? undefined : JSON.stringify(corpo),
  });
  const t = await r.text();
  return { status: r.status, dados: t ? JSON.parse(t) : null };
}

const { dados: login } = await api("POST", "/auth/login", { usuario: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const email = `tela.login.${MARCA}@exemplo.com.br`;
const { dados: novo } = await api("POST", "/usuarios", { nome: `Tela login ${MARCA}`, email, senha: SENHA }, token);

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: true });
const erros = [];
try {
  const p = await navegador.newPage();
  await p.setViewport({ width: 1366, height: 1000 });
  p.on("pageerror", (e) => erros.push(String(e)));

  console.log("1. a tela de login pede o usuário");
  await p.goto(`${WEB}/login`, { waitUntil: "networkidle2" });
  await p.evaluate(() => { localStorage.clear(); sessionStorage.clear(); });
  await p.goto(`${WEB}/login`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#login-usuario", { timeout: 30000 }).catch(() => {});
  const campo = await p.$eval("#login-usuario", (e) => ({
    tipo: e.type, rotulo: e.closest("label")?.innerText.split("\n")[0] })).catch(() => null);
  checar("campo Usuário, de texto (não de e-mail)", campo?.tipo === "text" && /usu[aá]rio/i.test(campo?.rotulo ?? ""), campo);

  console.log("\n2. o administrador troca o usuário pela tela");
  await p.type("#login-usuario", "admin@botane.com.br");
  await p.type('input[type="password"]', "botane123");
  await Promise.all([p.waitForNavigation({ waitUntil: "networkidle2" }).catch(() => {}), p.click('button[type="submit"]')]);
  await p.goto(`${WEB}/usuarios/${novo.id}`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#usuario-login", { timeout: 30000 }).catch(() => {});
  const atual = await p.$eval("#usuario-login", (e) => e.value).catch(() => null);
  checar("o formulário mostra o usuário atual (o e-mail)", atual === email, atual);
  await p.click("#usuario-login");
  await p.keyboard.down("Control"); await p.keyboard.press("KeyA"); await p.keyboard.up("Control");
  await p.keyboard.press("Backspace");
  await p.type("#usuario-login", `Caixa ${MARCA}`);
  const digitado = await p.$eval("#usuario-login", (e) => e.value);
  checar("o campo tira espaço e põe em minúsculas enquanto digita", digitado === `caixa${MARCA}`, digitado);
  await p.evaluate(() => {
    const b = [...document.querySelectorAll('button[type="submit"]')].find((x) => /salvar/i.test(x.textContent));
    b?.scrollIntoView({ block: "center" }); b?.click();
  });
  await new Promise((r) => setTimeout(r, 2500));
  const { dados: u } = await api("GET", `/usuarios/${novo.id}`, undefined, token);
  checar("gravou o novo usuário", u?.login === `caixa${MARCA}`, u?.login);

  console.log("\n3. a pessoa entra com o usuário novo");
  await p.evaluate(() => { localStorage.clear(); sessionStorage.clear(); });
  await p.goto(`${WEB}/login`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#login-usuario", { timeout: 30000 });
  await p.type("#login-usuario", email);
  await p.type('input[type="password"]', SENHA);
  await p.click('button[type="submit"]');
  await new Promise((r) => setTimeout(r, 2500));
  const texto = await p.evaluate(() => document.body.innerText);
  checar("com o e-mail não entra mais, e a tela diz 'Usuário ou senha inválidos'",
    p.url().includes("/login") && /usuário ou senha inválidos/i.test(texto), texto.slice(0, 300));
  await p.click("#login-usuario");
  await p.keyboard.down("Control"); await p.keyboard.press("KeyA"); await p.keyboard.up("Control");
  await p.keyboard.press("Backspace");
  await p.type("#login-usuario", `CAIXA${MARCA}`);
  await Promise.all([p.waitForNavigation({ waitUntil: "networkidle2", timeout: 30000 }).catch(() => {}),
    p.click('button[type="submit"]')]);
  checar("com o usuário novo entra", !p.url().includes("/login"), p.url());
  checar("nenhum erro de JavaScript", !erros.length, erros);
} finally {
  await navegador.close();
  await api("PUT", `/usuarios/${novo.id}`, { papeis: [] }, token);
  await api("DELETE", `/usuarios/${novo.id}`, undefined, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
