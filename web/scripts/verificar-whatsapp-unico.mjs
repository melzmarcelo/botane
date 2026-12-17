/**
 * Administração ▸ WhatsApp — a tela única (04/12/2026, pedido do dono: "unificar as telas sobre WhatsApp em uma só,
 * selecionar a empresa, configurar cada uma e verificar os logs de envio").
 *
 *    node scripts/verificar-whatsapp-unico.mjs     (API na 9200 e o Next na 3100 de pé)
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
async function api(metodo, caminho, corpo, token) {
  const r = await fetch(API + caminho, {
    method: metodo,
    headers: { "Content-Type": "application/json", "X-Unidade": "1", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: corpo === undefined ? undefined : JSON.stringify(corpo),
  });
  const t = await r.text();
  return { status: r.status, dados: t ? JSON.parse(t) : null, total: r.headers.get("x-total-count") };
}

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;

console.log("0. a rota dos envios do assistente");
checar("sem login: 401", (await api("GET", "/assistente/mensagens")).status === 401);
const env = await api("GET", "/assistente/mensagens?limite=5", undefined, token);
checar("com admin.integracoes: a lista, paginada", env.status === 200 && Array.isArray(env.dados), env.status);

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1366, height: 950 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login", { timeout: 120000 });
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  console.log("\n1. a tela");
  await p.goto(`${WEB}/notificacoes`, { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector("[data-aba-whatsapp]", { timeout: 30000 });
  // 🔑 (09/12/2026) A tela virou Notificações (WhatsApp e e-mail).
  checar("o menu tem Administração ▸ Notificações", !!(await p.$('aside a[href="/notificacoes"]')));
  const abas = await p.$$eval("[data-aba-whatsapp]", (b) => b.map((x) => x.dataset.abaWhatsapp));
  checar("as cinco abas: números, notificações, assistente, envios e recebidos",
    JSON.stringify(abas) === JSON.stringify(["numeros", "notificacoes", "assistente", "envios", "recebidos"]), abas);
  checar("o seletor de loja aparece, com a loja atual", await p.$eval("#whatsapp-loja", (s) => s.value) === "1");
  await p.waitForSelector("#whatsapps-da-loja", { timeout: 20000 }).catch(() => {});
  checar("Números e avisos mostra os números da loja", !!(await p.$("#whatsapps-da-loja")));

  await p.click('[data-aba-whatsapp="notificacoes"]');
  await p.waitForSelector("#notificacoes-loja", { timeout: 20000 }).catch(() => {});
  checar("Notificações da loja abre o cartão, com os modelos", !!(await p.$("#notificacoes-loja")) && !!(await p.$("#notif-modelos")));

  await p.click('[data-aba-whatsapp="assistente"]');
  await p.waitForSelector("#salvar-assistente", { timeout: 20000 }).catch(() => {});
  checar("Assistente da equipe abre a configuração da casa, sem o seletor de loja",
    !!(await p.$("#salvar-assistente")) && !(await p.$("#whatsapp-loja")));

  await p.click('[data-aba-whatsapp="envios"]');
  await p.waitForFunction(() => /WhatsApp da loja/.test(document.body.innerText) && /Envios do assistente/.test(document.body.innerText),
                          { timeout: 20000 }).catch(() => {});
  checar("Envios mostra o histórico da loja e o do assistente",
    await p.evaluate(() => /WhatsApp da loja/.test(document.body.innerText) && /Envios do assistente/.test(document.body.innerText)));
  await p.waitForFunction(() => location.search.includes("aba=envios"), { timeout: 5000 }).catch(() => {});
  checar("a aba fica no endereço (F5 volta nela)", p.url().includes("aba=envios"), p.url());

  console.log("\n2. de onde saiu");
  await p.goto(`${WEB}/lojas/1`, { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector("main h1", { timeout: 20000 }).catch(() => {});
  // 17/12/2026: o aviso "o WhatsApp desta loja fica em Administração ▸ Notificações" saiu (limpeza das telas).
  checar("o cadastro da loja não tem mais o aviso de mudança", !(await p.$("#loja-whatsapp-link")));
  await p.goto(`${WEB}/integracoes`, { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForFunction(() => /Omie/.test(document.body.innerText), { timeout: 20000 }).catch(() => {});
  checar("Integrações não tem mais a aba Assistente",
    !(await p.evaluate(() => [...document.querySelectorAll("nav button")].some((b) => b.textContent.trim() === "Assistente"))));
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
