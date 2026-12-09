/**
 * A guarda do navegador antigo (09/12/2026, pedido do dono: o tablet de um cliente ficava para sempre em
 * "carregando…"). `components/guarda-navegador.tsx` é um script ES5 no <head>: se o sistema não der sinal de vida
 * (`SinalDeVida`) alguns segundos depois de a página carregar, troca a tela por uma explicação com o navegador do
 * aparelho. Aqui: (1) com o sistema rodando, ela NÃO aparece; (2) com os arquivos JavaScript do sistema bloqueados —
 * o que acontece num navegador velho que não consegue executá-los —, ela aparece, com o navegador e os botões.
 *
 *    node scripts/verificar-guarda-navegador.mjs     (Next na 3100 de pé)
 */
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
let ok = 0;
const falhas = [];
const checar = (nome, cond, detalhe = "") => {
  if (cond) { ok++; console.log(`  ok   ${nome}`); }
  else { falhas.push(nome); console.log(`  FALHA ${nome} ${typeof detalhe === "string" ? detalhe : JSON.stringify(detalhe)}`); }
};
const espera = (ms) => new Promise((r) => setTimeout(r, ms));
const GUARDA = "Este navegador não conseguiu abrir o sistema";

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: true });
try {
  console.log("\n1. com o sistema rodando, a guarda fica quieta");
  const p = await navegador.newPage();
  await p.goto(WEB + "/login", { waitUntil: "networkidle2", timeout: 120000 });
  checar("a guarda está no <head> da página", await p.evaluate(() => typeof window.__botaneLimpar === "function"));
  await espera(11000);
  checar("11 s depois de carregar, a tela de login continua (sem o aviso)",
    await p.evaluate((g) => !document.body.innerText.includes(g) && !!document.querySelector("input"), GUARDA));
  await p.close();

  console.log("\n2. sem conseguir rodar o JavaScript do sistema (navegador antigo), ela explica");
  // ⚠️ Perfil LIMPO: no ar, a parte 1 instala o service worker, e os arquivos viriam do cache dele sem passar pelo
  // bloqueio — o sistema rodaria e a guarda (corretamente) ficaria quieta. Um tablet novo não tem nada guardado.
  const limpo = await navegador.createBrowserContext();
  const q = await limpo.newPage();
  await q.setUserAgent("Mozilla/5.0 (Linux; Android 7.0; SM-T580) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/64.0.3282.137 Safari/537.36");
  await q.setRequestInterception(true);
  q.on("request", (r) => (r.url().includes("/_next/static/") && r.resourceType() === "script" ? r.abort() : r.continue()));
  await q.goto(WEB + "/login", { waitUntil: "load", timeout: 120000 });
  await q.waitForFunction((g) => document.body.innerText.includes(g), { timeout: 45000 }, GUARDA).catch(() => {});
  const tela = await q.evaluate(() => document.body.innerText);
  checar("aparece o aviso de navegador antigo", tela.includes(GUARDA), tela.slice(0, 200));
  checar("dizendo o que fazer (atualizar Chrome / WebView)", /Android System WebView/.test(tela) && /Chrome 111/.test(tela));
  checar("e o navegador do aparelho, para o suporte", tela.includes("Chrome/64.0.3282.137"));
  checar("com os botões Tentar de novo e Limpar e recarregar",
    await q.evaluate(() => ["Tentar de novo", "Limpar e recarregar"].every((t) =>
      [...document.querySelectorAll("button")].some((b) => b.textContent.trim() === t))));
} finally {
  await navegador.close();
}
console.log(`\n${ok} passaram, ${falhas.length} falharam`);
for (const f of falhas) console.log(`  - ${f}`);
process.exit(falhas.length ? 1 : 0);
