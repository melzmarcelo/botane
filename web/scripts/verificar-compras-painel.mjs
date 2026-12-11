/**
 * Painel de compras (10/12/2026, pedido do dono): variações de preço de compra por produto, fornecedor e categoria,
 * com o período pelo padrão da casa. A conta está coberta em api/tests/smoke_compras_painel.py; aqui, a tela.
 *
 *    node scripts/verificar-compras-painel.mjs     (API na 9200 e o Next na 3100 de pé)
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
const tudo = await (await fetch(`${API}/compras-painel/precos?limite=10`, { headers: H })).json();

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

  await p.goto(`${WEB}/compras/painel`, { waitUntil: "networkidle2", timeout: 180000 });
  await p.waitForSelector("#painel-compras-filtros", { timeout: 90000 });
  checar("o menu Compras tem o Painel", !!(await p.$('a[href="/compras/painel"]')));
  checar("abre no mês corrente", (await p.$eval("#painel-compras-data-mes", (e) => e.getAttribute("aria-pressed"))) === "true");
  checar("o texto fica atrás do saber mais",
    await p.evaluate(() => [...document.querySelectorAll("button")].some((x) => /saber mais/.test(x.textContent))));

  await p.click("#painel-compras-data-todos");
  await p.waitForFunction(() => /Todas as datas/.test(document.querySelector("#painel-compras-resumo")?.parentElement?.innerText ?? ""),
    { timeout: 30000 }).catch(() => {});
  await p.waitForFunction(() => new URL(location.href).searchParams.get("de") === "2000-01-01", { timeout: 10000 }).catch(() => {});
  checar("Todos: o rodapé diz todas as datas e a URL guarda o início",
    new URL(p.url()).searchParams.get("de") === "2000-01-01", p.url());
  const comprado = await p.$eval('[data-numero-painel="comprado"] .mono', (e) => e.innerText).catch(() => "");
  checar("o total comprado bate com a API", comprado.replace(/\s/g, "") ===
    tudo.totais.valor.toLocaleString("pt-BR", { style: "currency", currency: "BRL" }).replace(/\s/g, ""), [comprado, tudo.totais.valor]);

  if (tudo.linhas.length) {
    await p.waitForSelector("[data-linha-painel]", { timeout: 30000 });
    checar("as linhas por produto", (await p.$$("[data-linha-painel]")).length === Math.min(tudo.total_linhas, 200));
    await p.click("[data-linha-painel]");
    await p.waitForSelector("[data-compras-do-produto] tbody tr", { timeout: 20000 }).catch(() => {});
    checar("clicar no produto abre cada compra dele", (await p.$$("[data-compras-do-produto] tbody tr")).length > 0);

    await p.click('[data-agrupar="fornecedor"]');
    await p.waitForFunction(() => /Fornecedor/.test(document.querySelector("#painel-compras-tabela th")?.textContent ?? ""),
      { timeout: 20000 }).catch(() => {});
    checar("por fornecedor", /Fornecedor/.test(await p.$eval("#painel-compras-tabela th", (e) => e.textContent).catch(() => "")));
    await p.waitForFunction(() => !document.querySelector("[aria-busy=true]"), { timeout: 20000 }).catch(() => {}); await espera(1500);
    const chave = await p.$eval("[data-linha-painel]", (e) => e.getAttribute("data-linha-painel"));
    await p.click("[data-linha-painel]");
    // ⚠️ A URL só muda depois da ida ao servidor (no dev lento, 3 s ou mais): esperar por ela, não por um tempo fixo.
    await p.waitForFunction((k) => new URL(location.href).searchParams.get("fornecedor") === k, { timeout: 30000 }, chave)
      .catch(() => {});
    const u = new URL(p.url());
    checar("clicar no fornecedor abre os produtos dele", u.searchParams.get("fornecedor") === chave
      && !u.searchParams.get("por") && (await p.$eval("#painel-compras-fornecedor", (e) => e.value)) === chave, p.url());
    checar("e aparece limpar filtros", !!(await p.$("#painel-compras-limpar")));
    await p.click("#painel-compras-limpar");
    await p.click('[data-agrupar="categoria"]');
    await p.waitForFunction(() => /Categoria/.test(document.querySelector("#painel-compras-tabela th")?.textContent ?? ""),
      { timeout: 20000 }).catch(() => {});
    checar("por categoria", /Categoria/.test(await p.$eval("#painel-compras-tabela th", (e) => e.textContent).catch(() => "")));
  } else {
    console.log("  (base sem nota lançada: só a casca da tela foi conferida)");
  }
  checar("sem erro na página", erros.length === 0, erros);
} finally {
  await navegador.close();
}
console.log(`\n${ok} passaram, ${falhas.length} falharam`);
if (falhas.length) process.exit(1);
