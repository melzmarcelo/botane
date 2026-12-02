/**
 * Gôndolas (176): marcar a gôndola e montar o planograma pela tela; o painel de reposição (lançar as
 * transferências depois de repor) e o fim do dia (fica, volta, sai). Regras em `api/tests/smoke_gondolas.py`.
 *
 *    node scripts/verificar-gondolas.mjs     (API na 9200 e o Next na 3100 de pé)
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
const saldo = (p, l) => sql("    cur.execute('SELECT quantidade FROM estoque_saldos WHERE id_produto = %s AND id_local = %s', (int(sys.argv[1]), int(sys.argv[2]))); r = cur.fetchone(); print(float(r['quantidade']) if r else 0.0)", p, l);

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const local = async (nome) => (await api("POST", "/locais", { nome: `${nome} ${MARCA}`, tipo: "SECO" }, token)).dados.id;
const est = await local("Estoque tela gond");
const gel = await local("Geladeira tela");
const novos = [est, gel];
const { dados: suco } = await api("POST", "/produtos", { nome: `Suco gondola tela ${MARCA}`, tipo: "REVENDA", um_estoque: "UN" }, token);
await api("POST", "/estoque/entradas", { id_produto: suco.id, quantidade: 20, custo_unitario: 3, id_local: est }, token);

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1300, height: 950 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login");
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  console.log("1. marcar a gôndola e montar o planograma");
  await p.goto(`${WEB}/gondolas`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#escolher-gondolas", { timeout: 30000 });
  checar("o menu tem Gôndolas e Reposição de gôndolas",
    !!(await p.$('a[href="/gondolas"]')) && !!(await p.$('a[href="/gondolas/reposicao"]')));
  // Quais locais são gôndolas fica numa janela (a loja tem muitos locais), com busca.
  await p.click("#escolher-gondolas");
  await p.waitForSelector("#procurar-local-gondola", { timeout: 10000 });
  await p.type("#procurar-local-gondola", `Geladeira tela ${MARCA}`);
  checar("a busca da janela filtra os locais", (await p.$$("#lista-locais-gondola [data-local]")).length === 1);
  await p.click(`[data-exposicao="${gel}"]`);
  await p.waitForFunction((id) => document.querySelector(`[data-exposicao="${id}"]`)?.checked, { timeout: 10000 }, gel);
  await p.click("#fechar-escolher-gondolas");
  await p.waitForSelector(`[data-abastece="${gel}"]`, { timeout: 10000 });
  checar("a gôndola marcada vira aba e já fica aberta", !!(await p.$(`[data-aba-gondola="${gel}"][aria-selected="true"]`)));
  await p.select(`[data-abastece="${gel}"]`, String(est));
  await esperar(1200);
  const cfg = sql("    cur.execute('SELECT exposicao, id_local_abastece FROM locais_estoque WHERE id = %s', (int(sys.argv[1]),)); r = cur.fetchone(); print(r['exposicao'], r['id_local_abastece'])", gel);
  checar("marcada como gôndola, abastecida pelo estoque", cfg === `True ${est}`, cfg);
  await p.waitForSelector("#incluir-item-gondola", { timeout: 10000 });
  await p.click("#incluir-item-gondola");
  await p.waitForSelector("#gondola-produto", { timeout: 10000 });
  await p.type("#gondola-produto", `Suco gondola tela ${MARCA}`);
  await p.waitForSelector(`[data-sugestao="${suco.id}"]`, { timeout: 15000 }).catch(() => {});
  await p.keyboard.press("Enter");
  await esperar(400);
  await p.type("#gondola-alvo", "12");
  await p.type("#gondola-ponto", "3");
  await p.click("#gondola-gravar");
  await p.waitForSelector("[data-item-gondola]", { timeout: 10000 }).catch(() => {});
  checar("o suco entra no planograma (todo dia, 12, repor no 3)",
    /12\s*UN/.test(await p.$eval('[data-secao-camada="FIXO"]', (e) => e.textContent).catch(() => "")));
  await p.click("#ver-dia");
  await p.waitForSelector("#planograma-do-dia", { timeout: 10000 }).catch(() => {});
  checar("\"como fica num dia\" mostra o suco (todo dia vale em qualquer dia)",
    (await p.$eval("#planograma-do-dia", (e) => e.textContent).catch(() => "")).toUpperCase().includes(`SUCO GONDOLA TELA ${MARCA}`));

  console.log("\n2. a reposição do dia");
  await p.goto(`${WEB}/gondolas/reposicao`, { waitUntil: "networkidle2" });
  const linha = `[data-linha-reposicao="${gel}:${suco.id}"]`;
  await p.waitForSelector(linha, { timeout: 30000 }).catch(() => {});
  const texto = await p.$eval(linha, (e) => e.textContent).catch(() => "");
  checar("o suco aparece: repor 12, pegar no estoque, em ruptura (a gôndola está vazia)",
    /12\s*UN/.test(texto) && texto.toUpperCase().includes(`ESTOQUE TELA GOND ${MARCA}`) && /ruptura/.test(texto), texto);
  checar("a quantidade a levar já vem 12", await p.$eval(`${linha} [data-levar]`, (i) => i.value) === "12");
  await p.$eval(`${linha} [data-levar]`, (i) => i.select());
  await p.type(`${linha} [data-levar]`, "10");
  await p.click("#lancar-reposicao");
  await p.waitForFunction(() => /transferência lançada/.test(document.body.innerText), { timeout: 15000 }).catch(() => {});
  checar("lança o que se levou de fato (10): geladeira 10, estoque 10",
    saldo(suco.id, gel) === "10.0" && saldo(suco.id, est) === "10.0", [saldo(suco.id, gel), saldo(suco.id, est)]);

  console.log("\n3. o fim do dia");
  await p.click("#aba-fim");
  const fim = `[data-linha-fim="${gel}:${suco.id}"]`;
  await p.waitForSelector(fim, { timeout: 15000 }).catch(() => {});
  checar("a sobra aparece com a sugestão FICA (amanhã continua no planograma)",
    await p.$eval(`${fim} [data-acao-fim="FICA"]`, (b) => b.getAttribute("aria-pressed")).catch(() => "") === "true");
  await p.click(`${fim} [data-acao-fim="VOLTA"]`);
  await p.$eval(`${fim} [data-qtd-fim]`, (i) => i.select());
  await p.type(`${fim} [data-qtd-fim]`, "4");
  checar("voltar já sugere o abastecimento da gôndola",
    await p.$eval(`${fim} [data-destino-fim]`, (s) => s.value) === String(est));
  await p.click("#confirmar-fim-do-dia");
  await p.waitForFunction(() => /Fim do dia confirmado/.test(document.body.innerText), { timeout: 15000 }).catch(() => {});
  checar("4 voltam para o estoque: geladeira 6, estoque 14",
    saldo(suco.id, gel) === "6.0" && saldo(suco.id, est) === "14.0", [saldo(suco.id, gel), saldo(suco.id, est)]);

  console.log("\n4. etapa 2: conferir a gôndola (cega) pelo celular");
  await p.setViewport({ width: 420, height: 900 });
  await p.goto(`${WEB}/gondolas/conferir`, { waitUntil: "networkidle2" });
  await p.waitForSelector(`[data-gondola="${gel}"]`, { timeout: 30000 });
  await p.click(`[data-gondola="${gel}"]`);
  const item = `[data-conferir="${suco.id}"]`;
  await p.waitForSelector(item, { timeout: 15000 }).catch(() => {});
  const textoItem = await p.$eval(item, (e) => e.textContent).catch(() => "");
  checar("o suco aparece com o que deve ter (12), sem o saldo do sistema", /deve ter 12/.test(textoItem) && !/sistema/i.test(textoItem), textoItem);
  await p.type(`${item} [data-contado]`, "5");
  await p.$eval("#lancar-conferencia", (b) => b.scrollIntoView({ block: "center" }));
  await p.click("#lancar-conferencia");
  await p.waitForSelector("#resultado-conferencia", { timeout: 15000 }).catch(() => {});
  checar("lançada: mostra a diferença (-1, o sistema tinha 6) e a geladeira fica com 5",
    /-1/.test(await p.$eval("#resultado-conferencia", (e) => e.textContent).catch(() => "")) && saldo(suco.id, gel) === "5.0",
    saldo(suco.id, gel));
  await p.setViewport({ width: 1300, height: 950 });

  console.log("\n5. etapa 2: os indicadores");
  await p.goto(`${WEB}/gondolas/reposicao`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#aba-indicadores", { timeout: 20000 });
  await p.click("#aba-indicadores");
  await p.waitForSelector("#ind-taxa", { timeout: 20000 }).catch(() => {});
  checar("a aba Indicadores mostra a taxa de ruptura do período", /%|—/.test(await p.$eval("#ind-taxa", (e) => e.textContent).catch(() => "")));
  // O botão só aparece depois que o catálogo de relatórios chega (ele é grande).
  await p.waitForFunction(() => [...document.querySelectorAll("button")].some((b) => b.textContent.trim() === "Imprimir"),
                          { timeout: 30000 }).catch(() => {});
  checar("e o botão Imprimir do relatório",
    await p.evaluate(() => [...document.querySelectorAll("button")].some((b) => b.textContent.trim() === "Imprimir")));

  checar("nenhum erro de JavaScript nas telas", !erros.length, erros);
} finally {
  await navegador.close();
  sql("    ids = [int(x) for x in sys.argv[1:]]\n    cur.execute('DELETE FROM gondola_itens WHERE id_local = ANY(%s)', (ids,))\n"
      + "    cur.execute('UPDATE locais_estoque SET exposicao = false, id_local_abastece = NULL, ativo = false WHERE id = ANY(%s)', (ids,))",
      ...novos);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
for (const f of falhas) console.log("  -", f);
process.exit(falhas.length ? 1 : 0);
