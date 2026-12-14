/**
 * Etapa 3 dos pedidos (218, 14/12/2026): a ordem de serviço — pela TELA.
 * As regras estão em `api/tests/smoke_ordens_servico.py`; aqui se confere o que a bancada vê e marca.
 *
 *   1. o pedido "tudo na entrega" nasce com a OS: o quadro Ordem de serviço e a fase "em produção";
 *   2. a Produção (OS): o calendário mostra a OS no dia; a vista por produto soma as duas OS do mesmo produto
 *      e marcar a linha marca as duas;
 *   3. o detalhe da OS: marcar a separação deixa a OS pronta e o pedido "aguardando entrega"; o menu tem a Produção.
 *
 *    node scripts/verificar-os.mjs     (API na 9200 e o Next na 3100 de pé)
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
const dia = new Date(Date.now() + 9 * 86400000).toISOString().slice(0, 10);
const { dados: prods } = await api("GET", "/orcamentos/produtos", undefined, token);
const prod = (prods ?? []).find((x) => x.preco);
const criados = [];
async function novo(sufixo, quantidade) {
  const { status, dados } = await api("POST", "/pedidos", {
    chave: `verif-os-${sufixo}-${MARCA}`, nome: `Cliente OS ${sufixo} ${MARCA}`, telefone: "(47) 99120-5584",
    canal: "WHATSAPP", modo: "RETIRADA", para_quando: `${dia}T15:00:00`, condicao_pagamento: "NA_ENTREGA",
    itens: [{ id_produto: prod.id, quantidade }],
  }, token);
  if (dados?.id) criados.push(dados.id);
  return { status, dados };
}
const a = await novo("A", 3);
const b = await novo("B", 4);
checar("os dois pedidos de teste nascem com OS", a.status === 200 && b.status === 200 && !!a.dados?.os && !!b.dados?.os,
       [a.status, b.status]);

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

  console.log("1. o pedido com a OS");
  await p.goto(`${WEB}/pedidos/${a.dados.id}`, { waitUntil: "networkidle2", timeout: 180000 });
  await p.waitForSelector("#pedido-os", { timeout: 60000 }).catch(() => {});
  checar("o quadro Ordem de serviço mostra a OS", /OS \d+/.test(await p.$eval("#pedido-os", (e) => e.innerText).catch(() => "")));
  checar("e o pedido aparece em produção", /em produção/i.test(await texto(p)));

  console.log("2. a Produção (OS)");
  await p.goto(`${WEB}/pedidos/producao?de=${dia}&ate=${dia}&busca=${MARCA}`, { waitUntil: "networkidle2", timeout: 180000 });
  await p.waitForSelector(`[data-os="${a.dados.numero}"]`, { timeout: 60000 }).catch(() => {});
  checar("o calendário mostra as duas OS no dia",
    !!(await p.$(`[data-os="${a.dados.numero}"]`)) && !!(await p.$(`[data-os="${b.dados.numero}"]`)));
  checar("o menu tem a Produção (OS)", !!(await p.$('aside a[href="/pedidos/producao"]')));
  await clicar(p, '[data-vista-os="produto"]');
  await p.waitForSelector("#os-por-produto", { timeout: 30000 }).catch(() => {});
  const sel = `[data-produto-os="${prod.nome.replace(/"/g, '\\"')}"]`;
  const linha = await p.$eval(sel, (e) => e.innerText).catch(() => "");
  checar("por produto: as duas OS somam numa linha (3 + 4 = 7)", /^\s*7/.test(linha) || /\b7\b/.test(linha.split("\n")[0]), linha.slice(0, 200));
  const meus = await p.$$eval(`${sel} [data-linha-os]`, (ls, m) => ls.filter((l) => l.innerText.includes(m)).length, MARCA).catch(() => 0);
  checar("com as duas OS embaixo", meus === 2, meus);

  console.log("3. o detalhe da OS");
  await p.goto(`${WEB}/pedidos/producao/${a.dados.os.id}`, { waitUntil: "networkidle2", timeout: 180000 });
  await p.waitForSelector("[data-setor-os]", { timeout: 60000 }).catch(() => {});
  checar("o pagamento aparece como situação, sem valor",
    /RECEBER/.test(await p.$eval("#os-pagamento", (e) => e.innerText).catch(() => "")) && !/R\$/.test(await texto(p)));
  await clicar(p, "[data-setor-os] input[type=checkbox]");
  await p.waitForFunction(() => document.querySelector("[data-setor-os] input[type=checkbox]")?.checked, { timeout: 15000 }).catch(() => {});
  const ultimo = await p.$$("input[type=checkbox]");
  await ultimo[ultimo.length - 1].evaluate((e) => { e.scrollIntoView({ block: "center" }); e.click(); });
  await p.waitForFunction(() => /pronta/i.test(document.querySelector("#os-situacao-detalhe")?.innerText ?? ""), { timeout: 15000 }).catch(() => {});
  checar("tudo marcado: a OS fica pronta", /pronta/i.test(await p.$eval("#os-situacao-detalhe", (e) => e.innerText).catch(() => "")));
  await p.goto(`${WEB}/pedidos/${a.dados.id}`, { waitUntil: "networkidle2", timeout: 180000 });
  await p.waitForSelector("#pedido-os", { timeout: 60000 }).catch(() => {});
  checar("e o pedido aguarda a entrega", /aguardando entrega/i.test(await texto(p)));
} finally {
  await navegador.close();
  for (const id of criados) await api("POST", `/pedidos/${id}/cancelar`, { motivo: "limpeza do teste" }, token);
  if (!portalAntes) await api("PUT", "/unidades/1/parametros", { ...par, reservas_ligado: portalAntes }, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
for (const x of falhas) console.log("  -", x);
process.exit(falhas.length ? 1 : 0);
