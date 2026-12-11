/**
 * Relatório em PDF sai como ARQUIVO com nome (11/12/2026, pedido do dono): "não abrir o relatório e sim sempre
 * com o período pelo padrão da casa. já fazer o download dele". Pela lista simples da ordem de compra: arquivo nos downloads, nenhuma aba nova.
 *
 *    node scripts/verificar-relatorio-arquivo.mjs     (API na 9200 e o Next na 3100 de pé)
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

import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const pasta = fs.mkdtempSync(path.join(os.tmpdir(), "botane-pdf-"));
const navegador = await puppeteer.launch({ executablePath: CHROME, headless: true });
const erros = [];
try {
  const p = await navegador.newPage();
  await p.setViewport({ width: 1366, height: 1000 });
  p.on("pageerror", (e) => erros.push(String(e)));
  const cdp = await p.createCDPSession();
  await cdp.send("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: pasta });
  await p.goto(`${WEB}/login`, { waitUntil: "networkidle2", timeout: 90000 });
  await p.evaluate((a, rf) => {
    localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", rf);
    localStorage.setItem("botane.unidade", "1");
  }, login.access_token, login.refresh_token);
  await p.goto(`${WEB}/compras/ordens`, { waitUntil: "networkidle2", timeout: 180000 });
  await p.waitForFunction(() => [...document.querySelectorAll("button")].some((b) => b.textContent.trim() === "Lista simples"),
    { timeout: 60000 });
  await p.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "Lista simples").click());
  await p.waitForSelector('[role="dialog"] [data-formato="pdf"]', { timeout: 30000 });
  checar("a lista simples tem o filtro de solicitante",
    await p.$eval('[role="dialog"]', (d) => /solicitante/i.test(d.innerText)));
  await p.click('[role="dialog"] [data-formato="pdf"]');
  await espera(800);
  const abas = (await navegador.pages()).length;
  await p.evaluate(() => [...document.querySelectorAll('[role="dialog"] button')]
    .find((b) => /^Imprimir PDF/.test(b.textContent.trim())).click());
  let arquivos = [];
  for (let i = 0; i < 40 && !arquivos.some((f) => f.endsWith(".pdf")); i++) {
    await espera(500);
    arquivos = fs.readdirSync(pasta);
  }
  const pdf = arquivos.find((f) => f.endsWith(".pdf"));
  checar("o PDF sai como arquivo, com o nome do relatório", !!pdf && /^(botane-)?ordem-de-compra-simples.*[.]pdf$/.test(pdf), arquivos);
  checar("e é um PDF de verdade", !!pdf && fs.readFileSync(path.join(pasta, pdf)).subarray(0, 5).toString() === "%PDF-");
  checar("nenhuma aba nova abriu", (await navegador.pages()).length === abas, (await navegador.pages()).length);
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
  fs.rmSync(pasta, { recursive: true, force: true });
}
console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
