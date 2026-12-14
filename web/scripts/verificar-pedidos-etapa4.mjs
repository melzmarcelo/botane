/**
 * Etapa 4 dos pedidos (219, 14/12/2026): saída para entrega, repetir pedido e capacidade do dia — pela TELA.
 * As regras estão em `api/tests/smoke_pedidos_etapa4.py`; aqui se confere o que a pessoa vê e clica.
 *
 *   1. Saiu para entrega: a janela pede quem leva; o pedido mostra a saída e a fase;
 *   2. Repetir pedido: abre o Novo pedido preenchido (cliente e itens), com o aviso de que está repetindo;
 *   3. Produção ▸ Por produto: definir a capacidade e ver o dia que passou.
 *
 *    node scripts/verificar-pedidos-etapa4.mjs     (API na 9200 e o Next na 3100 de pé)
 */
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
const MARCA = String(Date.now()).slice(-6);
let ok = 0;
const falhas = [];
const checar = (nome, cond, detalhe = "") => {
  if (cond) { ok++; console.log(`  ok   ${nome}`); }
  else { falhas.push(nome); console.log(`  FALHA ${nome} ${typeof detalhe === "string" ? detalhe : JSON.stringify(detalhe)}`); }
};
const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

async function api(metodo, caminho, corpo, token) {
  const r = await fetch(API + caminho, {
    method: metodo,
    headers: { "Content-Type": "application/json", "X-Unidade": "1", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: corpo === undefined ? undefined : JSON.stringify(corpo),
  });
  const texto = await r.text();
  let dados = null;
  try { dados = texto ? JSON.parse(texto) : null; } catch { dados = texto.slice(0, 200); }
  return { status: r.status, dados };
}

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const { dados: par } = await api("GET", "/unidades/1/parametros", undefined, token);
const portalAntes = par?.reservas_ligado;
if (!portalAntes) await api("PUT", "/unidades/1/parametros", { ...par, reservas_ligado: true }, token);
const dia = new Date(Date.now() + 25 * 86400000).toISOString().slice(0, 10);
const { dados: prods } = await api("GET", "/orcamentos/produtos", undefined, token);
const prod = (prods ?? []).find((x) => x.preco);
const criados = [];
const { status: st, dados: ped } = await api("POST", "/pedidos", {
  chave: `verif-e4-${MARCA}`, nome: `Cliente Etapa4 ${MARCA}`, telefone: "(47) 99120-5584", canal: "WHATSAPP",
  modo: "ENTREGA", endereco: "Rua das Missões, 455", para_quando: `${dia}T15:00:00`, condicao_pagamento: "NA_ENTREGA",
  itens: [{ id_produto: prod.id, quantidade: 10 }],
}, token);
if (ped?.id) criados.push(ped.id);
checar("o pedido de teste nasce", st === 200 && !!ped?.os, st);

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: true });
const clicar = async (p, seletor) => {
  await p.waitForSelector(seletor, { timeout: 20000 });
  await p.$eval(seletor, (e) => { e.scrollIntoView({ block: "center", behavior: "instant" }); e.click(); });
};
const texto = (p) => p.evaluate(() => document.body.innerText);
try {
  const p = await navegador.newPage();
  await p.setViewport({ width: 1366, height: 1000 });
  await p.goto(WEB + "/login", { timeout: 180000 });
  await p.evaluate((x, r) => { localStorage.setItem("botane.access", x); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  console.log("1. saiu para entrega");
  await p.goto(`${WEB}/pedidos/${ped.id}`, { waitUntil: "networkidle2", timeout: 180000 });
  await clicar(p, "#pedido-saiu");
  await p.waitForSelector("#pedido-entregador", { timeout: 15000 });
  await p.type("#pedido-entregador", "João moto");
  await p.evaluate(() => [...document.querySelectorAll("[role=dialog] button")].find((b) => b.innerText.trim() === "Saiu")?.click());
  await p.waitForSelector("#pedido-saida", { timeout: 15000 }).catch(() => {});
  checar("o pedido mostra a saída e quem leva", /João moto/.test(await p.$eval("#pedido-saida", (e) => e.innerText).catch(() => "")));
  checar("e a fase saiu para entrega", /saiu para entrega/i.test(await texto(p)));
  checar("com o botão de desfazer", !!(await p.$("#pedido-voltou")));

  console.log("2. repetir pedido");
  await clicar(p, "#pedido-repetir");
  await p.waitForSelector("#pedido-repetindo", { timeout: 30000 }).catch(() => {});
  checar("abre o Novo pedido avisando que repete", /Repetindo o pedido/.test(await p.$eval("#pedido-repetindo", (e) => e.innerText).catch(() => "")));
  checar("com o cliente preenchido", (await p.$eval("#casa-nome", (e) => e.value).catch(() => "")) === `Cliente Etapa4 ${MARCA}`);
  checar("e o produto nos itens", (await texto(p)).includes(prod.nome));

  console.log("3. capacidade do dia");
  await p.goto(`${WEB}/pedidos/producao?vista=produto&de=${dia}&ate=${dia}`, { waitUntil: "networkidle2", timeout: 180000 });
  const sel = `[data-produto-os="${prod.nome.replace(/"/g, '\\"')}"]`;
  await clicar(p, `${sel} [data-acao="capacidade"]`);
  await p.waitForSelector("#capacidade-valor", { timeout: 15000 });
  await p.type("#capacidade-valor", "3");
  await clicar(p, "#capacidade-salvar");
  await p.waitForSelector(`${sel} [data-excesso]`, { timeout: 15000 }).catch(() => {});
  const ex = await p.$eval(`${sel} [data-excesso]`, (e) => e.innerText).catch(() => "");
  checar("o dia que passa da capacidade aparece no produto", /Passa da capacidade/.test(ex), ex);
  await p.goto(`${WEB}/pedidos/${ped.id}`, { waitUntil: "networkidle2", timeout: 180000 });
  await p.waitForSelector("#pedido-capacidade", { timeout: 30000 }).catch(() => {});
  checar("e o pedido avisa", /capacidade do dia/i.test(await p.$eval("#pedido-capacidade", (e) => e.innerText).catch(() => "")));
} finally {
  await navegador.close();
  await api("PUT", "/ordens-servico/capacidade", { id_produto: prod.id, quantidade: null }, token);
  for (const id of criados) await api("POST", `/pedidos/${id}/cancelar`, { motivo: "limpeza do teste" }, token);
  if (!portalAntes) await api("PUT", "/unidades/1/parametros", { ...par, reservas_ligado: portalAntes }, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
for (const x of falhas) console.log("  -", x);
process.exit(falhas.length ? 1 : 0);
