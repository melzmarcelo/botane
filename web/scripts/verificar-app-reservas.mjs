/**
 * Pedidos do dono de 05/12/2026 (187): o app de reservas configurável por dentro do sistema, o horário de cada dia no
 * site, o "desenvolvido por" mesmo sem a barra das abas e a hora do aniversário na aba WhatsApp.
 *
 *    node scripts/verificar-app-reservas.mjs     (API na 9200 e o Next na 3100 de pé)
 *
 * ⚠️ Grava a configuração do app da loja 1 e devolve a de antes no `finally`.
 */
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
const SITE = `${WEB}/portal/?loja=1`;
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
  return { status: r.status, dados: t ? JSON.parse(t) : null };
}

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const { dados: antes } = await api("GET", "/reservas/app", undefined, token);

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1280, height: 950 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login", { timeout: 120000 });
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  console.log("1. Portal de Clientes ▸ App de reservas");
  await p.goto(`${WEB}/reservas/app`, { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector("#app-salvar", { timeout: 30000 });
  checar("o menu tem App de reservas", !!(await p.$('aside a[href="/reservas/app"]')));
  await p.click('[data-app-campo="titulo_reserva"]', { clickCount: 3 });
  await p.type('[data-app-campo="titulo_reserva"]', "Garanta sua mesa");
  await p.type("#app-aviso", "Fechado no dia 25/12. Boas festas!");
  const vales = await p.$('[data-app-chave="mostrar_vales"]');
  if (await vales.evaluate((c) => c.checked)) await vales.click();
  checar("a prévia acompanha o que se digita",
    await p.$eval("#app-previa", (d) => d.innerText.includes("Garanta sua mesa") && d.innerText.includes("Fechado no dia 25/12")));
  const resp = p.waitForResponse((r) => r.url().endsWith("/reservas/app") && r.request().method() === "PUT");
  await p.click("#app-salvar");
  checar("salvar grava", (await resp).status() === 200);

  console.log("\n2. o site com a configuração");
  const s = await navegador.newPage();
  s.on("pageerror", (e) => erros.push(String(e)));
  await s.setViewport({ width: 390, height: 844 });
  await s.goto(SITE, { waitUntil: "networkidle2" });
  await s.waitForFunction(() => document.querySelector("#linha-dias")?.textContent !== "…", { timeout: 20000 }).catch(() => {});
  checar("a faixa da reserva com o título da casa",
    await s.$eval("#ir-reservar strong", (e) => e.textContent) === "Garanta sua mesa");
  checar("o aviso no topo do início", await s.$eval("#aviso-inicio", (e) => !e.hidden && e.textContent.includes("Fechado no dia 25/12")));
  checar("vales escondidos", !(await s.$("#ir-vale")) && !(await s.$("#ir-meus-vales")));

  console.log("\n3. o horário de cada dia");
  const { dados: casa } = await api("GET", "/publico/1/casa");
  const linha = await s.$eval("#linha-dias", (e) => e.textContent);
  const horarios = [...new Set((casa.semana || []).map((d) => `${d.abre}–${d.fecha}`))];
  checar("a linha mostra o horário de cada faixa de dias (não só o de hoje)",
    horarios.length > 0 && horarios.every((h) => linha.includes(h)) && !/hoje/.test(linha), { linha, horarios });

  console.log("\n4. o 'desenvolvido por' sem a barra das abas");
  checar("com a barra à vista, só o crédito dela aparece",
    await s.evaluate(() => getComputedStyle(document.querySelector("#credito-solto")).display === "none"
      && !document.querySelector("#abas").hidden));
  await s.evaluate(() => { document.body.dataset.telaAtual = "quem"; });
  checar("sem a barra (tela do telefone), o crédito aparece no fim da página",
    await s.evaluate(() => getComputedStyle(document.querySelector("#credito-solto")).display !== "none"
      && /Desenvolvido por/.test(document.querySelector("#credito-solto").textContent)));
  // A base local tem uma loja só: a resposta de /publico/lojas finge duas, para a tela de escolha aparecer.
  const sem = await navegador.newPage();
  await sem.setViewport({ width: 390, height: 844 });
  await sem.setRequestInterception(true);
  sem.on("request", (r) => (r.url().endsWith("/publico/lojas")
    ? r.respond({ status: 200, contentType: "application/json", headers: { "Access-Control-Allow-Origin": "*" },
                  body: JSON.stringify([{ id: 1, nome: "Loja A" }, { id: 2, nome: "Loja B" }]) })
    : r.continue()));
  await sem.goto(`${WEB}/portal/`, { waitUntil: "networkidle2" });
  await sem.waitForSelector('[data-tela="lojas"][data-ativa]', { timeout: 15000 }).catch(() => {});
  checar("na tela de escolha de loja (sem a barra), o crédito aparece",
    await sem.evaluate(() => !!document.querySelector('[data-tela="lojas"][data-ativa]')
      && getComputedStyle(document.querySelector("#credito-solto")).display !== "none"
      && document.querySelector("#credito-solto").getBoundingClientRect().height > 0));

  console.log("\n5. a hora do aniversário na aba WhatsApp");
  await p.goto(`${WEB}/whatsapp?loja=1&aba=numeros`, { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector('[data-hora-aviso="ANIVERSARIO"]', { timeout: 20000 }).catch(() => {});
  checar("o aviso de aniversário tem 'Enviar a partir de'",
    !!(await p.$('[data-hora-aviso="ANIVERSARIO"]')) && !(await p.$('[data-hora-aviso="RESERVA_CONFIRMADA"]')));
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
  if (antes) {
    const { padrao, ...volta } = antes; // eslint-disable-line no-unused-vars
    await api("PUT", "/reservas/app", { ...volta, aviso_inicio: antes.aviso_inicio === antes?.padrao?.aviso_inicio ? "" : antes.aviso_inicio }, token);
  }
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
