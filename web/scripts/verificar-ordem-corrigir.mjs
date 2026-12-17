/**
 * Ordem de compra ▸ Corrigir (216, pedido do dono de 14/12/2026): trocar o PRODUTO e o FORNECEDOR do item, com o
 * motivo obrigatório, e a lista mostrando "alterado por …". As regras estão em `api/tests/smoke_ordens_compra.py`
 * (seção 216); aqui se confere a TELA.
 *
 *    node scripts/verificar-ordem-corrigir.mjs     (API na 9200 e o Next na 3100 de pé)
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
const { dados: fa } = await api("POST", "/fornecedores", { nome: `Atacado corrigir ${MARCA}`, fornecedor: true }, token);
const { dados: fb } = await api("POST", "/fornecedores", { nome: `Bazar corrigir ${MARCA}`, fornecedor: true }, token);
const novoProduto = (sufixo, nome, fornecedores) => api("POST", "/produtos", {
  codigo: `OCC${sufixo}${MARCA}`, nome, tipo: "INSUMO", um_estoque: "UN", um_compra: "UN", fator_compra: 1,
  status: "ATIVO", fornecedores,
}, token);
const { dados: p1 } = await novoProduto("A", `Farinha corrigir ${MARCA}`, [{ id_fornecedor: fa.id, preferencial: true }]);
const { dados: p2 } = await novoProduto("B", `Fubá corrigir ${MARCA}`, []);
const { status: stItem, dados: item } = await api("POST", "/ordens-compra", { id_produto: p1.id, quantidade: 3, um: "UN" }, token);
checar("o pedido de teste nasce", stItem === 201 && !!item?.id, item);

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: true });
const clicar = async (p, seletor) => {
  await p.waitForSelector(seletor, { timeout: 20000 });
  await p.$eval(seletor, (e) => { e.scrollIntoView({ block: "center", behavior: "instant" }); e.click(); });
};
const textoDaLinha = (p) => p.$eval(`li[data-ordem-item="${item.id}"]`, (e) => e.innerText).catch(() => "");
try {
  const p = await navegador.newPage();
  await p.setViewport({ width: 1366, height: 1000 });
  await p.goto(WEB + "/login", { timeout: 180000 });
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);
  await p.goto(`${WEB}/compras/ordens?busca=${MARCA}&tela=ordens`, { waitUntil: "networkidle2", timeout: 180000 });
  await p.waitForSelector(`li[data-ordem-item="${item.id}"]`, { timeout: 30000 });
  checar("a linha mostra o fornecedor principal", /ATACADO CORRIGIR/i.test(await textoDaLinha(p)), await textoDaLinha(p));

  await clicar(p, `li[data-ordem-item="${item.id}"] [data-acao="corrigir"]`);
  await p.waitForSelector("#ordem-corrigir-motivo", { timeout: 15000 });
  await clicar(p, "#ordem-salvar-correcao");
  await p.waitForFunction(() => /motivo/i.test(document.querySelector("[role=dialog]")?.innerText ?? ""), { timeout: 5000 }).catch(() => {});
  checar("sem motivo, a janela pede o motivo",
    /Informe o motivo/i.test(await p.evaluate(() => document.querySelector("[role=dialog]")?.innerText ?? "")));

  // Troca o produto (pelo código, como no pedido pelo teclado) e escolhe outro fornecedor.
  await p.click("#ordem-corrigir-produto", { clickCount: 3 });
  await p.keyboard.press("Backspace");
  await p.type("#ordem-corrigir-produto", `OCCB${MARCA}`);
  await new Promise((r) => setTimeout(r, 1200));
  await p.keyboard.press("Tab");
  await p.click("#ordem-corrigir-fornecedor");
  await p.type("#ordem-corrigir-fornecedor", `Bazar corrigir ${MARCA}`);
  await new Promise((r) => setTimeout(r, 1200));
  await p.keyboard.press("Tab");
  await p.type("#ordem-corrigir-motivo", "o atacado está sem farinha");
  await clicar(p, "#ordem-salvar-correcao");
  await p.waitForFunction((id) => /FUBÁ CORRIGIR/i.test(document.querySelector(`li[data-ordem-item="${id}"]`)?.innerText ?? ""),
                          { timeout: 15000 }, item.id).catch(() => {});
  const t = await textoDaLinha(p);
  checar("a linha passa a ser o outro produto", /FUBÁ CORRIGIR/i.test(t), t);
  checar("com o fornecedor escolhido", /BAZAR CORRIGIR/i.test(t) && !!(await p.$(`li[data-ordem-item="${item.id}"] [data-fornecedor-escolhido]`)), t);
  const alterado = await p.$eval(`li[data-ordem-item="${item.id}"] [data-alterado]`, (e) => e.innerText).catch(() => "");
  checar("e diz quem alterou e por quê", /alterado por/i.test(alterado) && alterado.includes("o atacado está sem farinha"), alterado);
} finally {
  await navegador.close();
  if (item?.id) await api("POST", `/ordens-compra/${item.id}/cancelar`, {}, token);
  for (const x of [p1, p2]) if (x?.id) await api("DELETE", `/produtos/${x.id}`, undefined, token);
  for (const x of [fa, fb]) if (x?.id) await api("DELETE", `/fornecedores/${x.id}`, undefined, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
for (const x of falhas) console.log("  -", x);
process.exit(falhas.length ? 1 : 0);
