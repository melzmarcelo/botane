/**
 * Atalhos de data (10/12/2026, pedido do dono): Hoje · Na semana · No mês · Todos · Escolher datas, nas telas com
 * filtro de período e na janela dos relatórios.
 *
 *    node scripts/verificar-atalhos-de-data.mjs     (API na 9200 e o Next na 3100 de pé)
 */
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
let ok = 0;
const falhas = [];
const checar = (nome, cond, detalhe = "") => {
  if (cond) { ok++; console.log(`  ok   ${nome}`); }
  else { falhas.push(nome); console.log(`  FALHA ${nome} ${typeof detalhe === "string" ? detalhe : JSON.stringify(detalhe)}`); }
};
const iso = (d) => d.toLocaleDateString("sv-SE");
const hoje = new Date();
const h = iso(hoje);
const ini = iso(new Date(hoje.getFullYear(), hoje.getMonth(), 1, 12));
const fimMes = iso(new Date(hoje.getFullYear(), hoje.getMonth() + 1, 0, 12));

const r = await fetch(`${API}/auth/login`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ usuario: "admin@botane.com.br", senha: "botane123" }) });
const login = await r.json();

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

  const url = () => new URL(p.url());
  async function tela(rota, prefixo) {
    await p.goto(`${WEB}${rota}`, { waitUntil: "networkidle2", timeout: 90000 });
    await p.waitForSelector(`#${prefixo}-hoje`, { timeout: 60000 }).catch(() => {});
    return !!(await p.$(`#${prefixo}-hoje`));
  }

  console.log("1. contas a pagar");
  checar("os atalhos aparecem", await tela("/financeiro/pagar", "pagar-data"));
  await p.click("#pagar-data-mes");
  await p.waitForFunction((a, b) => location.search.includes(`de=${a}`) && location.search.includes(`ate=${b}`),
    { timeout: 10000 }, ini, fimMes).catch(() => {});
  checar("No mês preenche do dia 1 ao último", url().searchParams.get("de") === ini && url().searchParams.get("ate") === fimMes,
    p.url());
  checar("e fica marcado", await p.$eval("#pagar-data-mes", (b) => b.getAttribute("aria-pressed")) === "true");
  await p.click("#pagar-data-hoje");
  await p.waitForFunction((a) => location.search.includes(`ate=${a}`) && location.search.includes(`de=${a}`),
    { timeout: 10000 }, h).catch(() => {});
  checar("Hoje preenche as duas com hoje", url().searchParams.get("de") === h && url().searchParams.get("ate") === h, p.url());
  await p.click("#pagar-data-todos");
  await p.waitForFunction(() => !location.search.includes("de="), { timeout: 10000 }).catch(() => {});
  checar("Todos limpa as datas", !url().searchParams.get("de") && !url().searchParams.get("ate"), p.url());
  const valores = await p.$$eval('input[type="date"]', (xs) => xs.map((x) => x.value));
  checar("e os campos ficam vazios", valores.every((v) => !v), valores);

  console.log("\n2. vendas e movimentos");
  checar("vendas tem os atalhos", await tela("/vendas", "vendas-data"));
  await p.click("#vendas-data-semana");
  await new Promise((x) => setTimeout(x, 800));
  const sem = [url().searchParams.get("de"), url().searchParams.get("ate")];
  checar("Na semana vai de segunda a domingo", sem[0] && new Date(sem[0] + "T12:00").getDay() === 1
    && new Date(sem[1] + "T12:00").getDay() === 0, sem);
  checar("movimentos de estoque tem os atalhos", await tela("/estoque?aba=movimentos", "mov-data"));
  checar("o fluxo de caixa não oferece Todos", await tela("/financeiro/fluxo", "fluxo-data")
    && !(await p.$("#fluxo-data-todos")));

  console.log("\n3. a janela do relatório");
  await tela("/financeiro/pagar", "pagar-data");
  await p.evaluate(() => {
    const b = [...document.querySelectorAll("button")].find((x) => /^imprimir/i.test(x.textContent.trim()));
    b?.click();
  });
  await p.waitForSelector("#relatorio-periodo-hoje", { timeout: 20000 }).catch(() => {});
  checar("a janela de imprimir tem os atalhos", !!(await p.$("#relatorio-periodo-hoje")));
  if (await p.$("#relatorio-periodo-todos")) {
    await p.click("#relatorio-periodo-todos");
    const de = await p.$$eval('[role=dialog] input[type="date"]', (xs) => xs.map((x) => x.value)).catch(() => []);
    checar("Todos no relatório é desde 01/01/2000 (vazio lá é o mês corrente)", de[0] === "2000-01-01", de);
  } else checar("Todos no relatório", false, "sem o botão");
  checar("nenhum erro de JavaScript", !erros.length, erros);
} finally {
  await navegador.close();
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
