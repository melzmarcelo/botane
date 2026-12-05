/**
 * Pedido do dono de 05/12/2026: a conferência com o PDV (por que o total difere, dia a dia), a taxa de
 * entrega à parte e o "Total como o PDV" no painel de vendas.
 *
 *    node scripts/verificar-conferencia-pdv.mjs     (API na 9200 e o Next na 3100 de pé)
 *
 * ⚠️ Só lê: usa as vendas que a base tiver no mês com mais venda do PDV.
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
async function api(caminho, token) {
  const r = await fetch(API + caminho, { headers: { "X-Unidade": "1", Authorization: `Bearer ${token}` } });
  return r.json();
}
const r = await fetch(API + "/auth/login", { method: "POST", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ email: "admin@botane.com.br", senha: "botane123" }) });
const login = await r.json();
const token = login.access_token;

// Um período com venda do PDV na base local.
const ultimas = await api("/vendas?origem=PDV_LEGAL&limite=1", token);
const lista = Array.isArray(ultimas) ? ultimas : ultimas.itens ?? [];
if (!lista.length) { console.log("Sem venda do PDV na base: nada a conferir."); process.exit(0); }
const fim = lista[0].data;
const inicio = `${fim.slice(0, 8)}01`;
const conf = await api(`/vendas/conferencia-pdv?inicio=${inicio}&fim=${fim}`, token);

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1366, height: 950 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login", { timeout: 120000 });
  await p.evaluate((a, f) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", f); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  console.log("1. Vendas ▸ Conferência com o PDV");
  await p.goto(`${WEB}/vendas/conferencia-pdv?de=${inicio}&ate=${fim}`, { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector("#conferencia-conta", { timeout: 30000 }).catch(() => {});
  checar("o menu tem a tela", !!(await p.$('aside a[href="/vendas/conferencia-pdv"]')) || !!(await p.$('a[href="/vendas/conferencia-pdv"]')));
  const conta = await p.$$eval("#conferencia-conta [data-conta]", (l) => l.map((e) => e.getAttribute("data-conta")));
  checar("a conta do período, do PDV ao Botané",
    JSON.stringify(conta) === JSON.stringify(["pdv", "taxa_entrega", "acrescimo", "reclassificadas", "so_botane", "botane"]), conta);
  const linhas = await p.$$eval("#conferencia-dias [data-conferencia-dia]", (l) => l.length);
  checar("uma linha por dia com venda", linhas === conf.dias.length, { linhas, api: conf.dias.length });
  const comDocs = await p.$("[data-ver-documentos]");
  if (comDocs) {
    await comDocs.click();
    checar("os documentos do dia abrem, com link para a venda", !!(await p.waitForSelector('#conferencia-dias a[href^="/vendas/"]', { timeout: 5000 }).catch(() => null)));
  }
  checar("o botão Reler o PDV está à mão", !!(await p.$("#conferencia-reler")));
  checar("e o relatório", !!(await p.$("button, a")) && (await p.evaluate(() => document.body.innerText.includes("Imprimir"))));

  console.log("\n2. o painel de vendas");
  await p.goto(`${WEB}/vendas/painel?de=${inicio}&ate=${fim}`, { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector("#painel-vendas-resumo", { timeout: 30000 }).catch(() => {});
  const painel = await api(`/vendas/painel?inicio=${inicio}&fim=${fim}`, token);
  if (painel.conferencia_pdv?.tem_pdv) {
    await p.waitForSelector("#painel-vendas-conferencia", { timeout: 15000 }).catch(() => {});
    checar("o quadro Conferência com o PDV aparece", !!(await p.$("#painel-vendas-conferencia")));
    checar("com o Total como o PDV", await p.$eval('[data-painel-conferencia="pdv"]', (e) => e.textContent.includes("Total como o PDV")).catch(() => false));
    checar("e o link para o dia a dia", await p.$eval("#painel-vendas-ir-conferencia", (a) => a.getAttribute("href").includes("/vendas/conferencia-pdv")).catch(() => false));
  } else {
    checar("sem PDV no período, sem o quadro", !(await p.$("#painel-vendas-conferencia")));
  }
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
