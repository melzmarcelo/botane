/**
 * Orçamentos e pedido digitado (215): montar o orçamento na tela (produto + item livre + sinal), marcar enviado,
 * ajustar (versão 2), aprovar → pedido; e digitar um pedido faturado. As regras estão em
 * `api/tests/smoke_orcamentos.py`; aqui se confere a TELA.
 *
 *    node scripts/verificar-orcamentos.mjs     (API na 9200 e o Next na 3100 de pé)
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
const { dados: parametros } = await api("GET", "/unidades/1/parametros", undefined, token);
if (!parametros.reservas_ligado) await api("PUT", "/unidades/1/parametros", { reservas_ligado: true }, token);
const { dados: prods } = await api("GET", "/orcamentos/produtos", undefined, token);
const prod = prods.find((p) => p.preco);
const amanha = new Date(Date.now() + 3 * 86400000).toISOString().slice(0, 10);
const daqui30 = new Date(Date.now() + 30 * 86400000).toISOString().slice(0, 10);

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1300, height: 950 } });
const texto = (p) => p.evaluate(() => document.body.innerText);
async function escrever(p, seletor, valor) {
  await p.waitForSelector(seletor, { visible: true });
  await p.$eval(seletor, (el) => { el.focus(); });
  await p.click(seletor, { clickCount: 3 });
  await p.keyboard.press("Backspace");
  await p.type(seletor, valor);
}
async function data(p, seletor, iso) {
  await p.waitForSelector(seletor, { timeout: 5000 });
  await p.$eval(seletor, (el, v) => {
    const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
    set.call(el, v); el.dispatchEvent(new Event("input", { bubbles: true }));
  }, iso);
}
async function incluirProduto(p) {
  await escrever(p, "#casa-busca-produto", prod.nome.slice(0, 8));
  // ⚠️ A busca roda a cada letra (com espera de 250 ms): clicar na lista da busca PARCIAL acerta um botão que some.
  await esperar(1200);
  await p.waitForSelector("[data-achados] button", { visible: true, timeout: 8000 });
  const botoes = await p.$$("[data-achados] button");
  const antes = (await p.$$("[data-item-casa]")).length;
  let alvo = botoes[0];
  for (const b of botoes) if ((await b.evaluate((x) => x.innerText)).includes(prod.nome)) { alvo = b; break; }
  await alvo.evaluate((x) => x.scrollIntoView({ block: "center" }));
  await alvo.click();
  await p.waitForFunction((n) => document.querySelectorAll("[data-item-casa]").length > n, { timeout: 5000 }, antes)
    .catch(async () => console.log("    (o item não entrou)", await p.evaluate(() => document.activeElement?.outerHTML?.slice(0, 120))));
}
/** ⚠️ Rola para o meio antes de clicar: a barra fixa de baixo cobre o que está no fim da tela. */
async function clicar(p, seletor) {
  await p.waitForSelector(seletor, { visible: true });
  await p.$eval(seletor, (x) => x.scrollIntoView({ block: "center" }));
  await p.click(seletor);
}
async function clicarTexto(p, seletor, trecho) {
  const els = await p.$$(seletor);
  for (const e of els) if ((await e.evaluate((x) => x.innerText)).includes(trecho)) { await e.click(); return true; }
  return false;
}

let idOrc = null;
const pedidos = [];
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login");
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  // ------------------------------------------------------------ montar o orçamento
  await p.goto(WEB + "/pedidos/orcamentos/novo", { waitUntil: "networkidle2" });
  await escrever(p, "#casa-nome", `Cliente Tela ${MARCA}`);
  await escrever(p, "#casa-telefone", "47991205584");
  await escrever(p, "#casa-ocasiao", "Aniversário");
  await clicar(p, '[data-modo="ENTREGA"]');
  await escrever(p, "#casa-endereco", "Rua da Tela, 10");
  await data(p, "#casa-dia", amanha);
  await incluirProduto(p);
  checar("o produto entra com o preço do cadastro", (await p.$$("[data-item-casa]")).length === 1);
  await clicar(p, "#casa-item-livre");
  await escrever(p, '[data-item-casa="1"] [data-campo="nome"]', `Bolo temático ${MARCA}`);
  await escrever(p, '[data-item-casa="1"] [data-campo="preco"] input', "15000");
  await escrever(p, "#casa-taxa input", "1500");
  await clicar(p, '[data-condicao="SINAL"]');
  await clicarTexto(p, "button", "50%");
  const totalTela = await p.$eval("[data-total-casa]", (e) => e.innerText);
  const esperado = (prod.preco + 150 + 15).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
  checar("a prévia do total soma produto + livre + taxa", totalTela.replace(/\s/g, " ") === esperado.replace(/\s/g, " "), [totalTela, esperado]);
  await clicar(p, "#orc-salvar");
  await p.waitForFunction(() => /\/pedidos\/orcamentos\/\d+$/.test(location.pathname), { timeout: 15000 });
  idOrc = Number((await p.evaluate(() => location.pathname)).split("/").pop());
  await p.waitForSelector("#orc-total");
  checar("salvo, abre o detalhe com o mesmo total", (await p.$eval("#orc-total", (e) => e.innerText)) === totalTela);
  checar("pede para gerar o PDF e marcar enviado", (await p.$eval("#orc-proximo", (e) => e.innerText)).includes("Gere o PDF"));

  // ------------------------------------------------------------ enviado, ajuste (v2)
  await clicar(p, "#orc-enviado");
  await p.waitForFunction(() => document.body.innerText.includes("versão 1 · enviada"), { timeout: 8000 });
  checar("marcado como enviado", true);
  await clicar(p, "#orc-editar");
  await p.waitForSelector("#orc-nota");
  await escrever(p, "#orc-nota", "mais 2 unidades");
  await escrever(p, '[data-item-casa="0"] [data-campo="quantidade"]', "3");
  await clicar(p, "#orc-salvar");
  await p.waitForSelector("#orc-versoes", { timeout: 10000 });
  checar("o ajuste depois do envio cria a v2 e lista as versões", (await p.$$("[data-versao]")).length === 2);
  checar("a nota da v2 aparece", (await texto(p)).includes("mais 2 unidades"));

  // ------------------------------------------------------------ aprovar → pedido
  await clicar(p, "#orc-aprovar");
  await p.waitForSelector("#orc-aprovar-confirmar", { visible: true });
  await clicar(p, "#orc-aprovar-confirmar");
  await p.waitForFunction(() => /^\/pedidos\/\d+$/.test(location.pathname), { timeout: 15000 });
  await p.waitForFunction(() => document.body.innerText.toLowerCase().includes("pedido de orçamento"), { timeout: 10000 });
  pedidos.push(Number((await p.evaluate(() => location.pathname)).split("/").pop()));
  const t = await texto(p);
  checar("aprovado abre o pedido criado, com o link ao orçamento", t.toLowerCase().includes("ver o orçamento (v2)"));
  checar("o pedido mostra o sinal e o item livre", t.includes("Sinal + restante") && t.includes(`Bolo temático ${MARCA}`));

  // ------------------------------------------------------------ pedido digitado, faturado
  await p.goto(WEB + "/pedidos", { waitUntil: "networkidle2" });
  checar("a lista de pedidos tem o + Novo pedido", !!(await p.$("#pedido-novo")));
  await clicar(p, "#pedido-novo");
  await p.waitForSelector("#casa-nome");
  await escrever(p, "#casa-nome", `Empresa Tela ${MARCA}`);
  await p.select("#casa-canal", "TELEFONE");
  await data(p, "#casa-dia", amanha);
  await incluirProduto(p);
  await clicar(p, '[data-condicao="FATURADO"]');
  await data(p, "#casa-vencimento", daqui30);
  await p.select("#casa-meio", "BOLETO");
  await clicar(p, "#pedido-salvar");
  await p.waitForFunction(() => /^\/pedidos\/\d+$/.test(location.pathname), { timeout: 15000 });
  await p.waitForFunction(() => document.body.innerText.toLowerCase().includes("pedido digitado"), { timeout: 10000 });
  pedidos.push(Number((await p.evaluate(() => location.pathname)).split("/").pop()));
  const t2 = await texto(p);
  checar("o pedido digitado abre confirmado e faturado", t2.includes("Faturado") && t2.includes("vence")
         && /confirmado|em produção/i.test(t2));  // 218: o faturado nasce com a OS (em produção)

  await p.goto(WEB + `/pedidos/orcamentos?busca=${MARCA}&situacao=todos`, { waitUntil: "networkidle2" });
  await p.waitForSelector("[data-orcamento]", { timeout: 10000 });
  checar("a lista de orçamentos mostra o aprovado e o pedido", (await texto(p)).includes("virou o pedido"));
  checar("sem erro de página", !erros.length, erros);
} finally {
  await navegador.close();
  if (pedidos.length) sql("    cur.execute('UPDATE orcamentos SET id_pedido = NULL WHERE id_pedido = ANY(%s)', ([int(x) for x in sys.argv[1].split(',')],))\n    cur.execute('DELETE FROM pedidos WHERE id = ANY(%s)', ([int(x) for x in sys.argv[1].split(',')],))", pedidos.join(","));
  if (idOrc) sql("    cur.execute('DELETE FROM orcamentos WHERE id = %s', (int(sys.argv[1]),))", idOrc);
}

console.log(`\n${ok} ok, ${falhas.length} falha(s)`);
for (const f of falhas) console.log("  -", f);
process.exit(falhas.length ? 1 : 0);
