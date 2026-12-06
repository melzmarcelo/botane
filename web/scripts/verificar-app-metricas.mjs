/**
 * Pedido do dono de 06/12/2026 (192): a aba Métricas do App — quantas vezes cada cardápio foi acessado e se veio do
 * QR code ou de outro lugar.
 *
 *    node scripts/verificar-app-metricas.mjs     (API na 9200 e o Next na 3100 de pé)
 *
 * 1. o site do cliente, aberto como pelo QR de um cardápio (o endereço de sempre, `?loja=1&catalogo=`), grava a
 *    visita com a origem certa e o catálogo — e o F5 não conta outra visita;
 * 2. o link de divulgação (`&o=instagram`) chega como Instagram;
 * 3. a aba Métricas mostra os números, a origem, o cardápio (com o detalhe) e os links para divulgar.
 * ⚠️ Deixa na base local as visitas de teste que fizer (hoje, loja 1).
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
  const r = await fetch(API + caminho, { headers: { "X-Unidade": "1", ...(token ? { Authorization: `Bearer ${token}` } : {}) } });
  return r.json();
}
const espera = (ms) => new Promise((ok) => setTimeout(ok, ms));
const hoje = new Date().toLocaleDateString("sv-SE");

const r = await fetch(API + "/auth/login", { method: "POST", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ email: "admin@botane.com.br", senha: "botane123" }) });
const login = await r.json();
const token = login.access_token;
const metricas = () => api(`/reservas/app/metricas?inicio=${hoje}&fim=${hoje}`, token);
const daOrigem = (m, o) => m.origens.find((x) => x.origem === o)?.visitas ?? 0;
const catalogos = await api("/publico/1/catalogos");
const cat = (Array.isArray(catalogos) ? catalogos : []).find((c) => c.origem === "PRODUTOS" && !c.exige_cadastro && !c.cardapio_vivo);

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 390, height: 844 } });
try {
  const erros = [];
  console.log("1. o site, aberto pelo QR de um cardápio");
  if (!cat) {
    console.log("  (sem catálogo aberto de produtos na loja 1: pulando o site)");
  } else {
    const antes = await metricas();
    const ctx = await navegador.createBrowserContext();
    const s = await ctx.newPage();
    s.on("pageerror", (e) => erros.push(String(e)));
    await s.goto(`${WEB}/portal/?loja=1&catalogo=${cat.id}#cardapio`, { waitUntil: "networkidle2", timeout: 120000 });
    await s.waitForFunction(() => document.body.dataset.telaAtual === "cardapio", { timeout: 20000 }).catch(() => {});
    checar("o QR abre o cardápio", await s.evaluate(() => document.body.dataset.telaAtual) === "cardapio");
    // F5: a mesma sessão continua (não é outra visita).
    await s.reload({ waitUntil: "networkidle2" });
    await espera(1500);
    await s.goto("about:blank");  // o `pagehide` manda o que faltou
    await espera(1500);
    const depois = await metricas();
    checar("+1 visita pelo QR do cardápio (o F5 não conta outra)",
      daOrigem(depois, "qr-cardapio") - daOrigem(antes, "qr-cardapio") === 1,
      { antes: daOrigem(antes, "qr-cardapio"), depois: daOrigem(depois, "qr-cardapio") });
    const c0 = antes.catalogos.find((x) => x.id_catalogo === cat.id);
    const c1 = depois.catalogos.find((x) => x.id_catalogo === cat.id);
    checar("o cardápio conta a abertura, vinda do QR", c1 && c1.via_qr - (c0?.via_qr ?? 0) === 1, { c0, c1 });

    console.log("\n2. o link de divulgação do Instagram");
    const ctx2 = await navegador.createBrowserContext();
    const s2 = await ctx2.newPage();
    s2.on("pageerror", (e) => erros.push(String(e)));
    await s2.goto(`${WEB}/portal/?loja=1&o=instagram`, { waitUntil: "networkidle2", timeout: 120000 });
    await espera(1000);
    checar("o endereço fica limpo (sem o o=)", !s2.url().includes("o=instagram"), s2.url());
    await s2.goto("about:blank");
    await espera(1500);
    const m2 = await metricas();
    checar("+1 visita do Instagram", daOrigem(m2, "instagram") - daOrigem(depois, "instagram") === 1);
    await ctx.close();
    await ctx2.close();
  }

  console.log("\n3. a aba Métricas");
  const p = await navegador.newPage();
  await p.setViewport({ width: 1366, height: 950 });
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login", { timeout: 120000 });
  await p.evaluate((a, f) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", f); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);
  await p.goto(`${WEB}/reservas/app`, { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector("#app-abas", { timeout: 30000 });
  checar("o App tem as abas Configuração e Métricas",
    JSON.stringify(await p.$$eval("[data-app-aba]", (l) => l.map((a) => a.dataset.appAba))) === '["Configuração","Métricas"]');
  await p.click('[data-app-aba="Métricas"]');
  await p.waitForSelector("#metricas-numeros", { timeout: 30000 });
  checar("a aba abre em /reservas/app/metricas", p.url().includes("/reservas/app/metricas"));
  checar("a aba Métricas fica marcada", await p.$eval('[data-app-aba="Métricas"]', (a) => a.getAttribute("aria-current") === "page"));
  checar("oito números no topo", (await p.$$("#metricas-numeros [data-metrica]")).length === 8);
  await p.click('[data-metricas-atalho="7 dias"]');
  await p.waitForFunction(() => location.search.includes("de="), { timeout: 10000 }).catch(() => {});
  await p.waitForSelector("#metricas-numeros", { timeout: 30000 });
  checar("o atalho de período vai para a URL", p.url().includes("de="), p.url());
  const m = await api(`/reservas/app/metricas?inicio=${new URL(p.url()).searchParams.get("de")}&fim=${hoje}`, token);
  if (m.resumo.visitas) {
    await p.waitForSelector("#metricas-origens", { timeout: 15000 });
    const linhas = await p.$$eval("#metricas-origens [data-origem]", (l) => l.map((x) => x.dataset.origem));
    checar("uma linha por origem", linhas.length === m.origens.length, { linhas, api: m.origens.length });
    if (m.catalogos.length) {
      await p.click("[data-catalogo-medido]");
      checar("o cardápio abre o detalhe (origem, seções, pratos)", !!(await p.waitForSelector("[data-catalogo-detalhe]", { timeout: 5000 }).catch(() => null)));
    }
    checar("visitas por dia, separando o QR", !!(await p.$("#metricas-por-dia svg")));
    checar("o funil", !!(await p.$("#metricas-funil")));
  }
  checar("os links para divulgar, com o=", await p.$$eval("#metricas-links code", (l) => l.length > 0 && l.every((c) => /[?&]o=/.test(c.textContent))));
  checar("o Imprimir está à mão", await p.evaluate(() => document.body.innerText.includes("Imprimir")));
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
