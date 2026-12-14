/**
 * Crédito do cliente (220, 14/12/2026 — decisão do dono: "crédito no próximo pedido") — pela TELA.
 * As regras estão em `api/tests/smoke_creditos_cliente.py`; aqui se confere o que a pessoa vê e clica.
 *
 *   1. Cancelar o pedido com o sinal pago: a janela avisa que vira crédito, e o pedido mostra o crédito gerado;
 *   2. Pedidos ▸ Créditos de clientes: o cliente na lista, os movimentos e Devolver (parte);
 *   3. Novo pedido: digitado o telefone, avisa o crédito;
 *   4. O próximo pedido mostra o que foi abatido.
 *
 * ⚠️ Usa um telefone sorteado: o crédito que sobra no fim é devolvido, para não pesar em outro roteiro.
 *
 *    node scripts/verificar-creditos.mjs     (API na 9200 e o Next na 3100 de pé)
 */
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
const MARCA = String(Date.now()).slice(-6);
const TEL = `479${String(Math.floor(10_000_000 + Math.random() * 89_999_999))}`;
const FONE = `(${TEL.slice(0, 2)}) ${TEL.slice(2, 7)}-${TEL.slice(7)}`;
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
const dia = new Date(Date.now() + 20 * 86400000).toISOString().slice(0, 10);
const pedido = (sufixo, valor, extra) => api("POST", "/pedidos", {
  chave: `verif-cred-${sufixo}-${MARCA}`, nome: `Cliente Crédito ${MARCA}`, telefone: FONE, canal: "WHATSAPP",
  modo: "RETIRADA", para_quando: `${dia}T15:00:00`,
  itens: [{ nome: `Bolo ${sufixo} ${MARCA}`, quantidade: 1, preco_unitario: valor }], ...extra,
}, token);
const criados = [];
const { status: st, dados: a } = await pedido("a", 200, { condicao_pagamento: "SINAL", sinal_valor: 80, meio_pagamento: "PIX", recebido_agora: true });
if (a?.id) criados.push(a.id);
checar("o pedido A nasce com o sinal de 80 recebido", st === 200 && a?.recebido === 80, st);

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: true });
const clicar = async (p, seletor) => {
  await p.waitForSelector(seletor, { timeout: 20000 });
  await p.$eval(seletor, (e) => { e.scrollIntoView({ block: "center", behavior: "instant" }); e.click(); });
};
const textoDe = (p, sel) => p.$eval(sel, (e) => e.innerText).catch(() => "");
try {
  const p = await navegador.newPage();
  await p.setViewport({ width: 1366, height: 1000 });
  await p.goto(WEB + "/login", { timeout: 180000 });
  await p.evaluate((x, r) => { localStorage.setItem("botane.access", x); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  console.log("1. cancelar o pedido com o sinal pago");
  await p.goto(`${WEB}/pedidos/${a.id}`, { waitUntil: "networkidle2", timeout: 180000 });
  await p.waitForFunction(() => [...document.querySelectorAll("button")].some((b) => b.innerText.trim() === "Cancelar"), { timeout: 30000 });
  await p.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.innerText.trim() === "Cancelar")?.click());
  await p.waitForSelector("#cancelar-vira-credito", { timeout: 15000 }).catch(() => {});
  checar("a janela avisa que o recebido vira crédito", /crédito do cliente/.test(await textoDe(p, "#cancelar-vira-credito")));
  await p.type("[role=dialog] input", "cliente adiou");
  await p.evaluate(() => [...document.querySelectorAll("[role=dialog] button")].find((b) => b.innerText.trim() === "Cancelar pedido")?.click());
  await p.waitForSelector("#pedido-credito-gerado", { timeout: 15000 }).catch(() => {});
  checar("o pedido mostra os 80 que viraram crédito", /80,00.*crédito do cliente/.test(await textoDe(p, "#pedido-credito-gerado")));

  console.log("2. Créditos de clientes");
  await p.goto(`${WEB}/pedidos/creditos?busca=${TEL}`, { waitUntil: "networkidle2", timeout: 180000 });
  const linha = `[data-credito="${TEL}"]`;
  await p.waitForSelector(linha, { timeout: 30000 }).catch(() => {});
  checar("o cliente está na lista com 80 de crédito", /80,00/.test(await textoDe(p, linha)));
  checar("o menu tem Créditos de clientes", !!(await p.$('aside a[href="/pedidos/creditos"]')));
  await clicar(p, `${linha} button.link-acao`);
  await p.waitForSelector(`[data-movimentos="${TEL}"]`, { timeout: 10000 }).catch(() => {});
  checar("abrir mostra o movimento, com o pedido", /gerado[\s\S]*pedido/i.test(await textoDe(p, `[data-movimentos="${TEL}"]`)));
  await clicar(p, `${linha} [data-acao="devolver"]`);
  await p.waitForSelector("#credito-devolver-motivo", { timeout: 15000 });
  await p.evaluate(() => { const i = document.querySelector("[role=dialog] input"); i.focus(); i.select(); });
  await p.keyboard.type("1000");   // o campo de moeda é em centavos: 1000 = R$ 10,00
  await p.type("#credito-devolver-motivo", "devolvido em Pix");
  await clicar(p, "#credito-devolver-salvar");
  await p.waitForFunction((s) => /70,00/.test(document.querySelector(s)?.innerText ?? ""), { timeout: 15000 }, linha).catch(() => {});
  checar("devolvidos 10, o crédito fica 70", /70,00/.test(await textoDe(p, linha)), await textoDe(p, linha));

  console.log("3. Novo pedido avisa o crédito");
  await p.goto(`${WEB}/pedidos/novo`, { waitUntil: "networkidle2", timeout: 180000 });
  await p.waitForSelector("#casa-telefone", { timeout: 30000 });
  await p.type("#casa-telefone", FONE);
  await p.waitForSelector("#pedido-credito-aviso", { timeout: 15000 }).catch(() => {});
  checar("digitado o telefone, avisa os 70 de crédito", /70,00/.test(await textoDe(p, "#pedido-credito-aviso")));

  console.log("4. o próximo pedido abate");
  const { dados: b } = await pedido("b", 150, { condicao_pagamento: "SINAL", sinal_valor: 50, meio_pagamento: "PIX" });
  if (b?.id) criados.push(b.id);
  await p.goto(`${WEB}/pedidos/${b.id}`, { waitUntil: "networkidle2", timeout: 180000 });
  await p.waitForSelector("#pedido-credito-usado", { timeout: 30000 }).catch(() => {});
  checar("o pedido B mostra os 70 abatidos do crédito", /70,00/.test(await textoDe(p, "#pedido-credito-usado")));
  checar("e a parte Crédito na tabela", !!(await p.$('tr[data-titulo="CREDITO"]')));
} finally {
  await navegador.close();
  for (const id of criados) await api("POST", `/pedidos/${id}/cancelar`, { motivo: "limpeza do teste" }, token);
  // O cancelamento devolve o crédito ao telefone sorteado: baixá-lo, para não pesar em nada.
  const { dados: s } = await api("GET", `/pedidos/creditos/saldo?telefone=${TEL}`, undefined, token);
  if (s?.saldo > 0) await api("POST", "/pedidos/creditos/devolver", { telefone: TEL, valor: s.saldo, motivo: "limpeza do teste" }, token);
  if (!portalAntes) await api("PUT", "/unidades/1/parametros", { ...par, reservas_ligado: portalAntes }, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
for (const x of falhas) console.log("  -", x);
process.exit(falhas.length ? 1 : 0);
