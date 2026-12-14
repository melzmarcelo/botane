/**
 * Etapa 2 dos pedidos (217, 14/12/2026): o pagamento do pedido por parcela e o contas a receber geral — pela TELA.
 * As regras estão em `api/tests/smoke_contas_receber.py`; aqui se confere o que a pessoa vê e clica.
 *
 *   1. o pedido com sinal aparece "aguardando pagamento", com o quadro Pagamento (sinal e restante);
 *   2. Receber o sinal tira o "aguardando"; Entregue abre a janela do restante e entrega recebendo;
 *   3. o contas a receber geral: lançar um título à mão e recebê-lo; o menu tem os dois "a receber".
 *
 *    node scripts/verificar-pedido-pagamento.mjs     (API na 9200 e o Next na 3100 de pé)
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
const amanha = new Date(Date.now() + 2 * 86400000).toISOString().slice(0, 10);
const { status: st, dados: ped } = await api("POST", "/pedidos", {
  chave: `verif-pag-${MARCA}`, nome: `Cliente Pagamento ${MARCA}`, telefone: "(47) 99120-5584", canal: "WHATSAPP",
  modo: "RETIRADA", para_quando: `${amanha}T15:00:00`, condicao_pagamento: "SINAL", sinal_valor: 70, meio_pagamento: "PIX",
  itens: [{ nome: `Bolo verif ${MARCA}`, quantidade: 1, preco_unitario: 200 }],
}, token);
checar("o pedido de teste nasce", st === 200 && !!ped?.id, ped);
let idManual = null;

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
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  console.log("1. o pedido com sinal");
  await p.goto(`${WEB}/pedidos/${ped.id}`, { waitUntil: "networkidle2", timeout: 180000 });
  await p.waitForSelector('tr[data-titulo="SINAL"]', { timeout: 60000 }).catch(() => {});
  checar("aparece aguardando pagamento", /aguardando pagamento/i.test(await texto(p)));
  checar("o quadro Pagamento tem o sinal e o restante",
    !!(await p.$('tr[data-titulo="SINAL"]')) && !!(await p.$('tr[data-titulo="SALDO"]')));

  console.log("2. receber o sinal e entregar recebendo o restante");
  await clicar(p, 'tr[data-titulo="SINAL"] [data-acao="receber"]');
  await p.waitForSelector("#pedido-forma", { timeout: 15000 });
  await p.evaluate(() => [...document.querySelectorAll("[role=dialog] button")].find((b) => /^Receber/.test(b.innerText))?.click());
  await p.waitForFunction(() => /recebido/i.test(document.querySelector('tr[data-titulo="SINAL"]')?.innerText ?? ""),
                          { timeout: 15000 }).catch(() => {});
  checar("o sinal fica recebido", /recebido/i.test(await p.$eval('tr[data-titulo="SINAL"]', (e) => e.innerText).catch(() => "")));
  checar("e sai do aguardando pagamento", !/aguardando pagamento/i.test(await texto(p)));
  await clicar(p, "#pedido-entregar");
  await p.waitForFunction(() => /Falta receber/i.test(document.querySelector("[role=dialog]")?.innerText ?? ""),
                          { timeout: 15000 }).catch(() => {});
  const janela = await p.evaluate(() => document.querySelector("[role=dialog]")?.innerText ?? "");
  checar("Entregue abre a janela com o que falta (130,00)", /130,00/.test(janela), janela.slice(0, 200));
  await p.select("#pedido-forma", "DINHEIRO");
  await p.evaluate(() => [...document.querySelectorAll("[role=dialog] button")].find((b) => /e entregar/.test(b.innerText))?.click());
  await p.waitForFunction(() => /entregue/i.test(document.querySelector("h1")?.parentElement?.innerText ?? ""),
                          { timeout: 15000 }).catch(() => {});
  await esperar(500);
  const saldo = await p.$eval('tr[data-titulo="SALDO"]', (e) => e.innerText).catch(() => "");
  checar("entregue, com o restante recebido em dinheiro", /recebido/i.test(saldo) && /dinheiro/i.test(saldo), saldo);

  console.log("3. o contas a receber geral");
  await p.goto(`${WEB}/financeiro/receber?aba=recebidos&busca=${MARCA}`, { waitUntil: "networkidle2", timeout: 180000 });
  await p.waitForSelector("#receber-lista li", { timeout: 30000 }).catch(() => {});
  checar("os dois títulos do pedido aparecem em Recebidos",
    (await p.$$eval("#receber-lista li", (ls) => ls.length).catch(() => 0)) === 2);
  checar("o menu tem Contas a receber e Consumo da equipe", await p.evaluate(() =>
    !!document.querySelector('aside a[href="/financeiro/receber"]') && /Consumo da equipe/.test(
      document.querySelector('aside a[href="/receber"]')?.innerText ?? "")));
  await p.goto(`${WEB}/financeiro/receber?busca=Empresa ${MARCA}`, { waitUntil: "networkidle2" });
  await clicar(p, "#receber-novo");
  await p.waitForSelector("#titulo-cliente", { timeout: 15000 });
  await p.type("#titulo-cliente", `Empresa ${MARCA}`);
  await p.type("#titulo-descricao", "Coffee break do evento");
  await p.type("#titulo-valor input", "45000");
  await clicar(p, "#receber-confirmar");
  await p.waitForFunction(() => document.querySelectorAll("#receber-lista li").length === 1, { timeout: 15000 }).catch(() => {});
  const linha = await p.$eval("#receber-lista li", (e) => e.innerText).catch(() => "");
  checar("o título lançado à mão aparece com 450,00", /Coffee break/.test(linha) && /450,00/.test(linha), linha);
  idManual = await p.$eval("#receber-lista li", (e) => Number(e.dataset.titulo)).catch(() => null);
  await clicar(p, '#receber-lista li [data-acao="receber"]');
  await p.waitForSelector("#receber-forma", { timeout: 15000 });
  await clicar(p, "#receber-confirmar");
  await p.waitForFunction(() => !document.querySelector("#receber-lista li"), { timeout: 15000 }).catch(() => {});
  checar("recebido, sai da aba A receber", !(await p.$("#receber-lista li")));
} finally {
  await navegador.close();
  if (idManual) {
    await api("POST", "/contas-receber/estornar", { ids: [idManual] }, token);
    await api("POST", "/contas-receber/cancelar", { ids: [idManual], motivo: "limpeza do teste" }, token);
  }
  if (!portalAntes) await api("PUT", "/unidades/1/parametros", { ...par, reservas_ligado: portalAntes }, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
for (const x of falhas) console.log("  -", x);
process.exit(falhas.length ? 1 : 0);
