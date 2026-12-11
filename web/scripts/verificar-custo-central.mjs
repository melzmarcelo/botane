/**
 * Custo centralizado (208, 11/12/2026, pedido do dono): o cartão na tela Empresa — prévia, aplicar, desligar.
 * com o período pelo padrão da casa. A regra está em api/tests/smoke_custo_central.py; aqui, a tela.
 *
 *    node scripts/verificar-custo-central.mjs     (API na 9200 e o Next na 3100 de pé)
 */
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
let ok = 0;
const falhas = [];
const checar = (nome, cond, detalhe = "") => {
  if (cond) { ok++; console.log(`  ok   ${nome}`); }
  else { falhas.push(nome); console.log(`  FALHA ${nome} ${typeof detalhe === "string" ? detalhe : JSON.stringify(detalhe)}`); }
};
const espera = (ms) => new Promise((x) => setTimeout(x, ms));

const r = await fetch(`${API}/auth/login`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ usuario: "admin@botane.com.br", senha: "botane123" }) });
const login = await r.json();
const H = { Authorization: `Bearer ${login.access_token}`, "X-Unidade": "1" };

const antes = await (await fetch(`${API}/empresa/custo-central`, { headers: H })).json();
const navegador = await puppeteer.launch({ executablePath: CHROME, headless: true });
const erros = [];
try {
  const p = await navegador.newPage();
  await p.setViewport({ width: 1366, height: 1000 });
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(`${WEB}/login`, { waitUntil: "networkidle2", timeout: 90000 });
  await p.evaluate((a, rf) => {
    localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", rf);
    localStorage.setItem("botane.unidade", "1");
  }, login.access_token, login.refresh_token);
  await fetch(`${API}/empresa/custo-central`, { method: "PUT", headers: { ...H, "Content-Type": "application/json" },
    body: JSON.stringify({ id_unidade: null }) });
  await p.goto(`${WEB}/empresa`, { waitUntil: "networkidle2", timeout: 180000 });
  await p.waitForSelector("#custo-central-loja", { timeout: 90000 });
  checar("o cartão diz que cada loja tem o seu custo",
    /cada loja tem o seu próprio custo/.test(await p.$eval("#custo-central-situacao", (e) => e.innerText)));
  checar("sem mudança, sem botão de aplicar", !(await p.$("#custo-central-aplicar")));
  await p.select("#custo-central-loja", "1");
  await p.waitForSelector("#custo-central-previa", { timeout: 30000 });
  checar("escolher a loja mostra a prévia antes de gravar",
    /custo da loja/.test(await p.$eval("#custo-central-previa", (e) => e.innerText)));
  const ainda = await (await fetch(`${API}/empresa/custo-central`, { headers: H })).json();
  checar("a prévia não grava", ainda.id_unidade === null, ainda);
  await p.click("#custo-central-aplicar");
  await p.waitForSelector('[role="dialog"]', { timeout: 10000 });
  const resp = p.waitForResponse((r) => r.url().endsWith("/empresa/custo-central") && r.request().method() === "PUT");
  await p.evaluate(() => [...document.querySelectorAll('[role="dialog"] button')].find((b) => b.textContent.trim() === "Aplicar").click());
  checar("aplicar grava", (await resp).status() === 200);
  await p.waitForFunction(() => /Hoje o custo de todas as lojas é o da loja/.test(document.querySelector("#custo-central-situacao")?.innerText ?? ""),
    { timeout: 20000 }).catch(() => {});
  checar("o cartão passa a dizer qual loja centraliza",
    /Hoje o custo de todas as lojas é o da loja/.test(await p.$eval("#custo-central-situacao", (e) => e.innerText)));
  const depois = await (await fetch(`${API}/empresa/custo-central`, { headers: H })).json();
  checar("na base: a loja 1", depois.id_unidade === 1, depois);
  await p.select("#custo-central-loja", "");
  await p.waitForSelector("#custo-central-aplicar", { timeout: 10000 });
  checar("voltar para nenhuma oferece desligar",
    /Desligar/.test(await p.$eval("#custo-central-aplicar", (e) => e.textContent)));
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
  await fetch(`${API}/empresa/custo-central`, { method: "PUT", headers: { ...H, "Content-Type": "application/json" },
    body: JSON.stringify({ id_unidade: antes.id_unidade ?? null }) });
}
console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
