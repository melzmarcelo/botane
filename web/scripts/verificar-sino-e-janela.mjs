/**
 * Dois pedidos do dono de 03/12/2026, na tela:
 * 1. o SINO do topo conta os alertas da pessoa (vermelho com crítico) — e a ordem de compra "Urgente — hoje"
 *    esperando ser comprada aparece nele e na tela de Alertas, abrindo a aba A comprar;
 * 2. PDV Legal: "a cada hora" só em dias e horário escolhidos (181) — marcar, gravar, reabrir, tirar.
 * A regra do servidor está em `smoke_ordens_compra.py` (5b) e `smoke_agenda_janela.py`.
 *
 *    node scripts/verificar-sino-e-janela.mjs     (API na 9200 e o Next na 3100 de pé)
 *
 * ⚠️ Devolve a configuração do PDV e cancela o pedido no `finally`.
 */
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
const MARCA = String(Date.now()).slice(-6);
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
const { dados: pdvAntes } = await api("GET", "/pdv/config", undefined, token);
const { dados: prod } = await api("POST", "/produtos", { nome: `Sino ordem ${MARCA}`, tipo: "INSUMO", um_estoque: "UN" }, token);
let pedido = null;

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1366, height: 950 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login");
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  console.log("1. o sino e a ordem de compra urgente");
  // O administrador aprova: o pedido dele já nasce A comprar.
  pedido = (await api("POST", "/ordens-compra", { id_produto: prod.id, quantidade: 1, um: "UN", urgencia: "HOJE",
                                                  observacao: `sino ${MARCA}` }, token)).dados;
  checar("o pedido urgente nasce A comprar", pedido?.status === "A_COMPRAR", pedido);
  await p.goto(WEB + "/", { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector("#sino-contagem", { timeout: 20000 }).catch(() => {});
  const sino = await p.evaluate(() => {
    const s = document.querySelector("#sino-contagem");
    const l = document.querySelector("#sino-alertas");
    return s ? { texto: s.textContent.trim(), critico: s.dataset.critico, dica: l?.title ?? "", rotulo: l?.getAttribute("aria-label") } : null;
  });
  const { dados: lista } = await api("GET", "/alertas", undefined, token);
  checar("o sino mostra quantos alertas a pessoa tem",
    !!sino && sino.texto === (lista.length > 9 ? "9+" : String(lista.length)), { sino, n: lista.length });
  checar("vermelho, porque há crítico (o pedido urgente)", sino?.critico === "1", sino);
  checar("e o título do sino cita o pedido esperando compra", /esperando ser comprado/.test(sino?.dica ?? ""), sino?.dica);

  await p.goto(WEB + "/alertas", { waitUntil: "networkidle2" });
  await p.waitForFunction(() => document.body.innerText.includes("Pedido de compra esperando ser comprado"), { timeout: 20000 }).catch(() => {});
  checar("a tela de Alertas tem o pedido esperando compra",
    await p.evaluate(() => document.body.innerText.includes("Pedido de compra esperando ser comprado")));
  checar("e o link abre a aba A comprar",
    await p.evaluate(() => !!document.querySelector('a[href="/compras/ordens?aba=A_COMPRAR"]')));

  await p.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
  await p.goto(WEB + "/", { waitUntil: "networkidle2" });
  await p.waitForSelector("#avatar-ponto", { timeout: 20000 }).catch(() => {});
  checar("no celular (sem o sino), o ponto no avatar avisa",
    await p.evaluate(() => { const e = document.querySelector("#avatar-ponto"); return !!e && getComputedStyle(e).display !== "none"; }));
  await p.setViewport({ width: 1366, height: 950 });

  console.log("\n2. a janela do PDV: Ter a Sáb, das 9 às 18");
  await p.goto(WEB + "/integracoes?aba=pdv", { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForFunction(() => [...document.querySelectorAll("select")].some((s) => s.querySelector('option[value="HORARIA"]')),
                          { timeout: 30000 });
  await p.evaluate(() => {
    const s = [...document.querySelectorAll("select")].find((x) => x.querySelector('option[value="HORARIA"]'));
    const set = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set;
    set.call(s, "HORARIA");
    s.dispatchEvent(new Event("change", { bubbles: true }));
  });
  await p.waitForSelector("#pdv-com-janela", { timeout: 10000 });
  checar("com 'a cada hora', aparece a opção da janela", true);
  await p.click("#pdv-com-janela");
  await p.waitForSelector('[data-dia-janela="2"]', { timeout: 5000 });
  const marcados = await p.$$eval("[data-dia-janela]", (bs) => bs.filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => Number(b.dataset.diaJanela)));
  checar("a janela já sugere Ter a Sáb", JSON.stringify(marcados) === "[2,3,4,5,6]", marcados);
  checar("e das 9 às 18", (await p.$eval("#pdv-hora-de", (s) => s.value)) === "9" && (await p.$eval("#pdv-hora-ate", (s) => s.value)) === "18");
  const conta = await p.$eval("#pdv-janela-conta", (e) => e.innerText);
  checar("a conta diz quando roda e quantas buscas por semana (10 horas × 5 dias = 50)",
    /9h/.test(conta) && /18h/.test(conta) && /50 buscas por semana/.test(conta), conta);
  await p.evaluate(() => [...document.querySelectorAll('button[type="submit"]')].find((b) => b.innerText.trim() === "Salvar")?.click());
  await new Promise((r) => setTimeout(r, 1500));
  const { dados: depois } = await api("GET", "/pdv/config", undefined, token);
  checar("salvar grava a janela", JSON.stringify(depois.agenda_dias) === "[2,3,4,5,6]"
    && depois.agenda_hora_de === 9 && depois.agenda_hora_ate === 18 && depois.agenda_frequencia === "HORARIA", depois);
  await p.reload({ waitUntil: "networkidle2" });
  await p.waitForSelector("#pdv-com-janela", { timeout: 30000 });
  checar("reaberta, a tela mostra a janela gravada", await p.$eval("#pdv-com-janela", (c) => c.checked));
  await p.click("#pdv-com-janela");
  await p.evaluate(() => [...document.querySelectorAll('button[type="submit"]')].find((b) => b.innerText.trim() === "Salvar")?.click());
  await new Promise((r) => setTimeout(r, 1500));
  const { dados: sem } = await api("GET", "/pdv/config", undefined, token);
  checar("desmarcar e salvar tira a janela (volta ao dia inteiro)", sem.agenda_dias === null, sem);
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
  await api("PUT", "/pdv/config", { modo: pdvAntes.modo, ativa: pdvAntes.ativa, filiais: pdvAntes.filiais,
                                    agenda_frequencia: pdvAntes.agenda_frequencia, agenda_hora: pdvAntes.agenda_hora,
                                    agenda_janela_dias: pdvAntes.agenda_janela_dias,
                                    agenda_dias: pdvAntes.agenda_dias ?? [], agenda_hora_de: pdvAntes.agenda_hora_de,
                                    agenda_hora_ate: pdvAntes.agenda_hora_ate }, token);
  if (pedido?.id) await api("POST", `/ordens-compra/${pedido.id}/cancelar`, {}, token);
  if (prod?.id) await api("DELETE", `/produtos/${prod.id}`, undefined, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
