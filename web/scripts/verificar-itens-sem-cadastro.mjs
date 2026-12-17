/**
 * Itens sem cadastro (175): na contagem, "Item sem cadastro" (só a descrição) e o "vincular ao cadastro"; na
 * ordem de compra, "vincular ao cadastro" no item fora do cadastro. As regras estão em
 * `api/tests/smoke_itens_sem_cadastro.py`; aqui se confere a TELA.
 *
 *    node scripts/verificar-itens-sem-cadastro.mjs     (API na 9200 e o Next na 3100 de pé)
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
const novo = async (nome, extra = {}) =>
  (await api("POST", "/produtos", { nome, tipo: "INSUMO", um_estoque: "UN", ...extra }, token)).dados;
const base = await novo(`Sem cad tela base ${MARCA}`);
await api("POST", "/estoque/entradas", { id_produto: base.id, quantidade: 1, custo_unitario: 1, id_local: local.id }, token);
const { dados: inv } = await api("POST", "/inventarios", { locais: [local.id], produtos: [base.id], cega: false }, token);
const ordens = [];

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1200, height: 950 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login");
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  console.log("1. no inventário: item sem cadastro");
  await p.goto(`${WEB}/inventario/${inv.id}`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#incluir-sem-cadastro", { timeout: 30000 });
  await p.click("#incluir-sem-cadastro");
  await p.waitForSelector("#sem-cadastro-descricao", { timeout: 10000 });
  await p.type("#sem-cadastro-descricao", `Papel manteiga tela ${MARCA}`);
  await p.type("#sem-cadastro-qtd", "3");
  await p.type("#sem-cadastro-pedir", "2");
  await p.click("#sem-cadastro-gravar");
  await p.waitForSelector("[data-sem-cadastro]", { timeout: 10000 }).catch(() => {});
  const cartao = await p.$eval("[data-sem-cadastro]", (e) => e.textContent).catch(() => "");
  checar("entra na lista com a descrição, o contado e o pedido, marcado 'sem cadastro'",
    cartao.includes(`Papel manteiga tela ${MARCA}`) && /contado\s*3/.test(cartao) && /pedir\s*2/.test(cartao)
    && /sem cadastro/.test(cartao), cartao);

  console.log("\n2. vincular ao cadastro (contagem aberta): vira linha da contagem");
  // É o último botão da página (o fechar subiu para o topo): no rodapé, o aviso de instalar o app o cobre.
  await p.$eval('[data-sem-cadastro] [data-acao="vincular"]', (b) => b.scrollIntoView({ block: "center" }));
  await p.click('[data-sem-cadastro] [data-acao="vincular"]');
  await p.waitForSelector("#vincular-produto", { timeout: 10000 });
  checar("a janela oferece cadastrar o produto já com a descrição",
    (await p.$eval("#vincular-cadastrar", (a) => a.getAttribute("href"))).includes(encodeURIComponent(`Papel manteiga tela ${MARCA}`)));
  const cadastrado = await novo(`Papel manteiga cadastro ${MARCA}`);
  await p.click("#vincular-produto");
  await p.type("#vincular-produto", `cadastro ${MARCA}`);
  await p.waitForSelector(`[data-sugestao="${cadastrado.id}"]`, { timeout: 15000 }).catch(() => {});
  await p.keyboard.press("Enter");
  await esperar(500);
  await p.click("#vincular-gravar");
  await p.waitForFunction(() => /virou linha da contagem/.test(document.querySelector("#lista-sem-cadastro")?.textContent ?? ""),
                          { timeout: 15000 }).catch(() => {});
  checar("o item fica marcado como 'virou linha da contagem'",
    /virou linha da contagem/.test(await p.$eval("#lista-sem-cadastro", (e) => e.textContent).catch(() => "")));
  const linha = sql("    cur.execute('SELECT qtd_contada, qtd_pedir, incluido FROM inventario_itens WHERE id_inventario = %s AND id_produto = %s', (int(sys.argv[1]), int(sys.argv[2]))); r = cur.fetchone(); print(float(r['qtd_contada']), float(r['qtd_pedir']), r['incluido'])", inv.id, cadastrado.id);
  checar("e a linha nova da contagem tem os 3 contados e os 2 pedidos", linha === "3.0 2.0 True", linha);

  console.log("\n3. na ordem de compra: vincular o item fora do cadastro");
  const { dados: pedido } = await api("POST", "/ordens-compra", { descricao_livre: `Filme tela ${MARCA}`, quantidade: 4, um: "UN" }, token);
  ordens.push(pedido.id);
  const filme = await novo(`Filme cadastro ${MARCA}`);
  await p.goto(`${WEB}/compras/ordens?tela=ordens`, { waitUntil: "networkidle2" });
  await p.waitForSelector(`[data-ordem-item="${pedido.id}"]`, { timeout: 30000 });
  await p.click(`[data-ordem-item="${pedido.id}"] [data-acao="vincular"]`);
  await p.waitForSelector("#vincular-produto", { timeout: 10000 });
  await p.click("#vincular-produto");
  await p.type("#vincular-produto", `Filme cadastro ${MARCA}`);
  await p.waitForSelector(`[data-sugestao="${filme.id}"]`, { timeout: 15000 }).catch(() => {});
  await p.keyboard.press("Enter");
  await p.waitForSelector("#vincular-um", { timeout: 10000 }).catch(() => {});
  checar("a janela mostra a unidade do pedido (UN serve para o produto)",
    await p.$eval("#vincular-um", (s) => s.value).catch(() => "") === "UN");
  await p.click("#vincular-gravar");
  await p.waitForFunction((id) => !document.querySelector(`[data-ordem-item="${id}"] [data-acao="vincular"]`),
                          { timeout: 15000 }, pedido.id).catch(() => {});
  const texto = await p.$eval(`[data-ordem-item="${pedido.id}"]`, (e) => e.textContent).catch(() => "");
  checar("a linha passa a ser o produto, sem 'fora do cadastro'",
    texto.toUpperCase().includes(`FILME CADASTRO ${MARCA}`) && !/fora do cadastro/.test(texto), texto);

  checar("nenhum erro de JavaScript nas telas", !erros.length, erros);
} finally {
  await navegador.close();
  await api("DELETE", `/inventarios/${inv.id}`, undefined, token);
  if (ordens.length) sql("    cur.execute('DELETE FROM ordem_compra_itens WHERE id = ANY(%s)', ([int(x) for x in sys.argv[1:]],))", ...ordens);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
for (const f of falhas) console.log("  -", f);
process.exit(falhas.length ? 1 : 0);
