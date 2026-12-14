/**
 * Inventário (174): na tela da contagem, o mínimo do produto e "Pedir p/ compra"; ao fechar, o pedido vai
 * para a ordem de compra. E o botão da folha para contar no papel. As regras estão em
 * `api/tests/smoke_inventario_pedir.py`; aqui se confere a TELA.
 *
 *    node scripts/verificar-inventario-pedir.mjs     (API na 9200 e o Next na 3100 de pé)
 */
import { execFileSync } from "node:child_process";
import path from "node:path";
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

function sql(codigo, ...args) {
  const pastaApi = path.join(import.meta.dirname, "..", "..", "api");
  return execFileSync("python", ["-c", "import sys; from database import get_cursor\nwith get_cursor() as cur:\n" + codigo,
                                 ...args.map(String)], { cwd: pastaApi, encoding: "utf8" }).trim();
}

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const { dados: locais } = await api("GET", "/locais", undefined, token);
const local = locais[0];
const { dados: produto } = await api("POST", "/produtos", { nome: `Pedir tela ${MARCA}`, tipo: "INSUMO", um_estoque: "UN",
                                                            estoque_minimo: 8, um_compra: "CX", fator_compra: 12 }, token);
await api("POST", "/estoque/entradas", { id_produto: produto.id, quantidade: 3, custo_unitario: 2, id_local: local.id }, token);
const { status: stInv, dados: inv } = await api("POST", "/inventarios", { locais: [local.id], produtos: [produto.id], cega: false }, token);
if (stInv !== 201) { console.log("não abriu a contagem:", stInv, inv); process.exit(1); }
let fechada = false;

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1200, height: 950 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login");
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  console.log("1. o mínimo e o pedido na contagem");
  await p.goto(`${WEB}/inventario/${inv.id}`, { waitUntil: "networkidle2" });
  await p.waitForSelector("[data-pedir-qtd]", { timeout: 30000 });
  checar("a linha mostra o mínimo do produto", /mínimo\s*8\s*UN/.test(await p.$eval("[data-minimo]", (e) => e.textContent)));
  checar("o pedido sai na unidade de compra (CX) por padrão",
    await p.$eval("[data-pedir-um]", (s) => s.value) === "CX"
    && (await p.$$eval("[data-pedir-um] option", (os) => os.map((o) => o.value))).includes("UN"));
  await p.type("[data-pedir-qtd]", "2");
  await p.keyboard.press("Enter");
  await p.waitForFunction(() => /vai para a ordem de compra ao fechar/.test(document.querySelector("[data-pedir]")?.textContent ?? ""),
                          { timeout: 10000 }).catch(() => {});
  checar("grava sozinho e avisa que vai para a ordem ao fechar",
    /vai para a ordem de compra ao fechar/.test(await p.$eval("[data-pedir]", (e) => e.textContent)));
  const gravado = sql("    cur.execute('SELECT qtd_pedir, um_pedir FROM inventario_itens WHERE id_inventario = %s', (int(sys.argv[1]),)); r = cur.fetchone(); print(float(r['qtd_pedir'] or 0), r['um_pedir'])", inv.id);
  checar("no banco: 2 CX na linha da contagem", gravado === "2.0 CX", gravado);

  console.log("\n2. a folha para contar no papel");
  await p.evaluate(() => { window.open = () => { window.__aba = { location: {}, close() {} }; return window.__aba; }; });
  await p.click("#imprimir-folha-papel");
  await p.waitForSelector("#folha-imprimir", { timeout: 10000 }).catch(() => {});
  checar("Imprimir folha abre a escolha: contagem ou ajuste, PDF ou planilha (contagem e PDF marcados)",
    await p.evaluate(() => ["#folha-tipo-contagem", "#folha-tipo-ajuste", "#folha-formato-pdf", "#folha-formato-csv"]
      .every((s) => document.querySelector(s))
      && document.querySelector("#folha-tipo-contagem").checked && document.querySelector("#folha-formato-pdf").checked));
  await p.click("#folha-imprimir");
  await p.waitForFunction(() => String(window.__aba?.location?.href ?? "").startsWith("blob:"), { timeout: 15000 }).catch(() => {});
  const folha = await p.evaluate(async () => {
    const href = window.__aba?.location?.href;
    if (!href) return null;
    const b = await (await fetch(href)).blob();
    return { tipo: b.type, tamanho: b.size };
  });
  checar("o botão abre a folha em PDF", folha && folha.tipo === "application/pdf" && folha.tamanho > 1000, folha);

  console.log("\n3. contar, fechar e ver o pedido na ordem de compra");
  await p.type("input[data-parcela='0']", "3");
  await p.keyboard.press("Enter");
  await esperar(1200);
  await p.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "Fechar e acertar o estoque")?.click());
  await p.waitForFunction(() => /pedido para compra vai/.test(document.body.innerText), { timeout: 10000 }).catch(() => {});
  checar("a confirmação diz que o pedido vai para a ordem de compra",
    /1 pedido para compra vai para a ordem de compra/.test(await p.evaluate(() => document.body.innerText)));
  await p.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "Fechar e acertar")?.click());
  await p.waitForFunction(() => /foi para a ordem de compra/.test(document.body.innerText), { timeout: 15000 }).catch(() => {});
  fechada = true;
  await p.waitForSelector("[data-pedido-fechado]", { timeout: 10000 }).catch(() => {});
  const linhaFechada = await p.$eval("[data-pedido-fechado]", (e) => e.textContent).catch(() => "");
  checar("fechada: a linha mostra o pedido e que foi para a ordem de compra",
    /2\s*CX/.test(linhaFechada) && /foi para a ordem de compra/.test(linhaFechada), linhaFechada);
  const naOrdem = sql("    cur.execute(\"SELECT quantidade, um, status FROM ordem_compra_itens WHERE observacao = %s\", ('Inventário #' + sys.argv[1],)); r = cur.fetchone(); print(float(r['quantidade']), r['um'], r['status'])", inv.id);
  checar("na ordem de compra: 2 CX a comprar", naOrdem === "2.0 CX A_COMPRAR", naOrdem);

  checar("nenhum erro de JavaScript na tela", !erros.length, erros);
} finally {
  await navegador.close();
  if (!fechada) await api("DELETE", `/inventarios/${inv.id}`, undefined, token);
  sql("    cur.execute('UPDATE inventario_itens SET id_ordem_item = NULL WHERE id_inventario = %s', (int(sys.argv[1]),))\n"
      + "    cur.execute(\"DELETE FROM ordem_compra_itens WHERE observacao = %s\", ('Inventário #' + sys.argv[1],))", inv.id);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
for (const f of falhas) console.log("  -", f);
process.exit(falhas.length ? 1 : 0);
