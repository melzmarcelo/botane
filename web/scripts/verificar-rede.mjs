/**
 * Rede ▸ Visão geral, Estoque e Vendas (04/12/2026, pedido do dono). A regra está em `smoke_rede.py`; aqui, a TELA.
 *
 *    node scripts/verificar-rede.mjs     (API na 9200 e o Next na 3100 de pé)
 *
 * ⚠️ Cria uma filial e a DESATIVA no `finally`: filial de teste ativa muda a barra e a ficha do produto (10b0).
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
async function api(metodo, caminho, corpo, token, unidade = 1) {
  const r = await fetch(API + caminho, {
    method: metodo,
    headers: { "Content-Type": "application/json", "X-Unidade": String(unidade), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: corpo === undefined ? undefined : JSON.stringify(corpo),
  });
  const t = await r.text();
  return { status: r.status, dados: t ? JSON.parse(t) : null };
}
function sql(codigo, ...args) {
  const pastaApi = path.join(import.meta.dirname, "..", "..", "api");
  return execFileSync("python", ["-c", "import sys; from database import get_cursor\nwith get_cursor() as cur:\n" + codigo,
                                 ...args.map(String)], { cwd: pastaApi, encoding: "utf8" }).trim();
}

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const { dados: filial } = await api("POST", "/unidades", { nome: `Filial redeweb ${MARCA}`, apelido: `W${MARCA}` }, token);
const F = filial.id;
const { dados: locF } = await api("POST", "/locais", { nome: `REDEWEB F ${MARCA}`, tipo: "SECO", id_unidade: F }, token);
const { dados: locM } = await api("POST", "/locais", { nome: `REDEWEB M ${MARCA}`, tipo: "SECO" }, token);
const { dados: prod } = await api("POST", "/produtos", { nome: `AGUA REDEWEB ${MARCA}`, tipo: "INSUMO", um_estoque: "UN", status: "ATIVO" }, token);
await api("POST", "/estoque/entradas", { id_produto: prod.id, quantidade: 100, custo_unitario: 2, id_local: locM.id }, token);
await api("POST", "/estoque/entradas", { id_produto: prod.id, quantidade: 40, custo_unitario: 2, id_local: locF.id }, token, F);
const doc = `REDEWEB-${MARCA}`;
const hoje = new Date().toLocaleDateString("sv-SE");
await api("POST", "/vendas/importar", { vendas: [{ data: hoje, hora: "12:00:00", documento: doc, origem: "MANUAL",
  // ⚠️ (07/12/2026) Valor alto de propósito: o "mais vendido" é o top 15 do DIA na rede, e as suítes da API deixam
  // vendas de teste datadas de hoje — com R$ 20, a água caía para fora da lista depois de duas baterias no mesmo dia.
  itens: [{ id_produto: prod.id, quantidade: 2, valor_unitario: 5000 }] }] }, token, F);

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1366, height: 950 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login");
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  console.log("1. o menu Rede");
  await p.goto(`${WEB}/rede/estoque`, { waitUntil: "networkidle2", timeout: 120000 });
  checar("com duas lojas, o menu tem Rede: Visão geral, Estoque e Vendas",
    await p.evaluate(() => ["/rede", "/rede/estoque", "/rede/vendas"].every((h) => !!document.querySelector(`aside a[href="${h}"]`))));

  console.log("\n2. o estoque da rede");
  await p.waitForSelector(`[data-loja-estoque="${F}"]`, { timeout: 30000 });
  checar("um cartão por loja e o da rede", !!(await p.$('[data-loja-estoque="1"]')) && !!(await p.$("#rede-estoque-total")));
  await p.type("#rede-busca", `AGUA REDEWEB ${MARCA}`);
  await p.waitForSelector(`[data-produto-rede="${prod.id}"]`, { timeout: 15000 }).catch(() => {});
  const colunas = await p.evaluate((id, f) => {
    const tr = document.querySelector(`[data-produto-rede="${id}"]`);
    return tr ? { m: tr.querySelector('[data-qtd-loja="1"]')?.textContent, f: tr.querySelector(`[data-qtd-loja="${f}"]`)?.textContent,
                  rede: tr.lastElementChild?.textContent } : null;
  }, prod.id, F);
  // A venda de 2 na filial baixou o estoque dela: 40 − 2 = 38.
  checar("o produto mostra 100 na matriz, 38 na filial (40 menos a venda) e 138 na rede",
    /^100\b/.test(colunas?.m?.trim() ?? "") && /^38\b/.test(colunas?.f?.trim() ?? "") && /^138\b/.test(colunas?.rede?.trim() ?? ""), colunas);

  console.log("\n3. as vendas da rede");
  await p.goto(`${WEB}/rede/vendas?de=${hoje}&ate=${hoje}`, { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector(`[data-loja-vendas="${F}"]`, { timeout: 30000 });
  checar("a filial mostra os R$ 10.000 vendidos hoje",
    await p.$eval(`[data-loja-vendas="${F}"]`, (e) => /R\$\s?10\.000,00/.test(e.textContent)));
  checar("o cartão da rede e o 'mais vendido' com a água",
    !!(await p.$("#rede-vendas-total")) && await p.evaluate((n) => document.querySelector("#rede-mais-vendidos")?.textContent.includes(n),
      `AGUA REDEWEB ${MARCA}`));
  await p.setViewport({ width: 390, height: 844, isMobile: true });
  await p.reload({ waitUntil: "networkidle2" });
  await p.waitForSelector("#rede-vendas-total", { timeout: 30000 });
  checar("no celular a tela não rola para o lado", await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
  sql("    cur.execute('DELETE FROM venda_itens WHERE id_venda IN (SELECT id FROM vendas WHERE documento = %s)', (sys.argv[1],))\n    cur.execute('DELETE FROM vendas WHERE documento = %s', (sys.argv[1],))", doc);
  await api("DELETE", `/produtos/${prod.id}`, undefined, token);
  sql("    cur.execute('UPDATE locais_estoque SET ativo = false WHERE id = ANY(%s)', ([int(sys.argv[1]), int(sys.argv[2])],))", locF.id, locM.id);
  sql("    cur.execute('UPDATE unidades SET ativo = false WHERE id = %s', (int(sys.argv[1]),))", F);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
