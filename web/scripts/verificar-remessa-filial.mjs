/**
 * Transferência para a FILIAL sem local, impressão da remessa e cancelar pela lista (182, 03/12/2026).
 * 🔑 Pedidos do dono: "selecionar se é interno (padrão) ou para alguma filial — filial não seleciona local, a filial
 * aponta no recebimento"; "ao gerar uma remessa, permitir a impressão para mandar junto"; "permitir cancelar".
 * A regra do servidor está em `smoke_remessa_filial.py`.
 *
 *    node scripts/verificar-remessa-filial.mjs     (API na 9200 e o Next na 3100 de pé)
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
const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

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
const { dados: filial } = await api("POST", "/unidades", { nome: `Filial envio ${MARCA}`, apelido: `E${MARCA}` }, token);
const F = filial.id;
const { dados: camaraF } = await api("POST", "/locais", { nome: `CAMARA ENVIO ${MARCA}`, tipo: "SECO", id_unidade: F }, token);
const { dados: secoM } = await api("POST", "/locais", { nome: `SECO ENVIO ${MARCA}`, tipo: "SECO" }, token);
const { dados: prod } = await api("POST", "/produtos", { nome: `Envio filial ${MARCA}`, tipo: "INSUMO", um_estoque: "KG", status: "ATIVO" }, token);
await api("POST", "/estoque/entradas", { id_produto: prod.id, quantidade: 10, custo_unitario: 2, id_local: secoM.id }, token);

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1366, height: 950 } });
let idRem = null;
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  // A impressão abre a janela do sistema: conta as chamadas em vez de imprimir.
  await p.evaluateOnNewDocument(() => { window.__impressoes = 0; window.print = () => { window.__impressoes++; }; });
  const loja = async (u, rota) => {
    await p.goto(WEB + "/login");
    await p.evaluate((a, r, x) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", String(x)); },
                     login.access_token, login.refresh_token, u);
    await p.goto(WEB + rota, { waitUntil: "networkidle2", timeout: 120000 });
  };

  console.log("1. para a filial, sem local");
  await loja(1, "/estoque/transferencias/nova");
  await p.waitForSelector("#transf-tipo", { timeout: 30000 });
  checar("com filial, a transferência pergunta o tipo (interna é o padrão)",
    (await p.$eval("#transf-tipo", (s) => s.value)) === "interna" && !!(await p.$("#transf-destino")));
  await p.select("#transf-tipo", `loja:${F}`);
  await p.waitForFunction(() => !document.querySelector("#transf-destino"), { timeout: 5000 }).catch(() => {});
  checar("para a filial, o local some", !(await p.$("#transf-destino")));
  await p.type('#transferencia-lote input[type="text"], #transferencia-lote input:not([type])', `Envio filial ${MARCA}`);
  await p.waitForSelector(`[data-sugestao="${prod.id}"]`, { timeout: 15000 }).catch(() => {});
  checar("a busca de produto mostra a lista suspensa", !!(await p.$(`[data-sugestao="${prod.id}"]`)));
  await p.keyboard.press("Enter");
  await p.waitForSelector(`[data-qtd="${prod.id}"]`, { timeout: 15000 });
  await p.type(`[data-qtd="${prod.id}"]`, "3");
  await p.click("#transf-enviar");
  await p.waitForFunction(() => [...document.querySelectorAll("button")].some((b) => /^Transferir/.test(b.innerText) && b.closest('[role="dialog"]')), { timeout: 10000 });
  checar("a confirmação diz que o local é a filial que escolhe",
    await p.evaluate(() => /a filial escolhe ao receber/.test(document.querySelector('[role="dialog"]')?.innerText ?? "")));
  await p.evaluate(() => [...document.querySelectorAll('[role="dialog"] button')].find((b) => /^Transferir/.test(b.innerText))?.click());
  await p.waitForFunction(() => /remessa nº/.test(document.body.innerText), { timeout: 15000 }).catch(() => {});
  idRem = Number(sql("    cur.execute(\"SELECT max(t.id) AS id FROM transferencias t JOIN transferencia_itens i ON i.id_transferencia = t.id WHERE i.id_produto = %s\", (int(sys.argv[1]),)); print(cur.fetchone()['id'] or 0)", prod.id)) || null;
  checar("a remessa nasce sem local de destino",
    !!idRem && sql("    cur.execute('SELECT id_local_destino FROM transferencias WHERE id = %s', (int(sys.argv[1]),)); print(cur.fetchone()['id_local_destino'])", idRem) === "None");

  console.log("\n2. imprimir a remessa (o PDF no padrão do sistema, 04/12/2026)");
  await p.goto(`${WEB}/transferencias/${idRem}`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#remessa-imprimir", { timeout: 30000 });
  // ⚠️ Só o GET: a checagem de CORS (OPTIONS) também responde 200, sem o PDF.
  const resposta = p.waitForResponse((x) => x.url().includes(`/transferencias/${idRem}/remessa.pdf`)
    && x.request().method() === "GET", { timeout: 20000 })
    .catch(() => null);
  await p.click("#remessa-imprimir");
  const pdf = await resposta;
  checar("Imprimir pede o PDF da remessa", pdf?.status() === 200 && (pdf.headers()["content-type"] ?? "").includes("pdf"),
    pdf?.status());
  // ⚠️ O PDF abre numa ABA nova (o visualizador dela travava o resto do roteiro): fecha as abas extras.
  await esperar(1500);
  for (const outra of await navegador.pages()) if (outra !== p) await outra.close().catch(() => {});

  console.log("\n3. a filial recebe escolhendo o local");
  await loja(F, `/transferencias/${idRem}`);
  await p.waitForSelector(`[data-local-entrada="${prod.id}"]`, { timeout: 30000 });
  const sugerido = await p.$eval(`[data-local-entrada="${prod.id}"]`, (s) => s.value);
  checar("o local vem sugerido (o principal da filial, sem saldo lá ainda)", !!sugerido, sugerido);
  await p.select(`[data-local-entrada="${prod.id}"]`, String(camaraF.id));
  await p.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.innerText.trim() === "Receber no estoque")?.click());
  await p.waitForFunction(() => !!document.querySelector('[role="dialog"]'), { timeout: 5000 });
  await p.evaluate(() => [...document.querySelectorAll('[role="dialog"] button')].find((b) => b.innerText.trim() === "Receber")?.click());
  await p.waitForFunction(() => /Entrou em/.test(document.body.innerText), { timeout: 15000 }).catch(() => {});
  const naCamara = sql("    cur.execute('SELECT quantidade FROM estoque_saldos WHERE id_produto = %s AND id_local = %s', (int(sys.argv[1]), int(sys.argv[2]))); r = cur.fetchone(); print(float(r['quantidade']) if r else 0.0)", prod.id, camaraF.id);
  checar("recebido no local escolhido", naCamara === "3.0", naCamara);
  checar("e a tela diz onde entrou", await p.evaluate((n) => document.body.innerText.includes(n), `CAMARA ENVIO ${MARCA}`));

  console.log("\n4. cancelar pela lista");
  await loja(1, "/estoque/transferencias");
  const { dados: interna } = await api("POST", "/tarefas/transferir", {
    chave: crypto.randomUUID(), id_unidade_destino: F,
    itens: [{ id_produto: prod.id, id_local_origem: secoM.id, quantidade: 1 }] }, token);
  await p.goto(`${WEB}/estoque/transferencias`, { waitUntil: "networkidle2" });
  await p.waitForSelector(`[data-transferencia="${interna.id_envio}"]`, { timeout: 20000 });
  await p.click(`[data-transferencia="${interna.id_envio}"]`);
  await p.waitForSelector(`[data-cancelar-transferencia="${interna.id_envio}"]`, { timeout: 10000 });
  checar("a remessa em trânsito oferece imprimir e cancelar",
    !!(await p.$(`[data-imprimir-remessa="${interna.remessas[0]}"]`)));
  await p.click(`[data-cancelar-transferencia="${interna.id_envio}"]`);
  await p.waitForFunction(() => !!document.querySelector('[role="dialog"]'), { timeout: 5000 });
  await p.evaluate(() => [...document.querySelectorAll('[role="dialog"] button')].find((b) => b.innerText.trim() === "Cancelar a transferência")?.click());
  await esperar(1500);
  const { dados: rem2 } = await api("GET", `/transferencias/${interna.remessas[0]}`, undefined, token);
  checar("cancelada (nada entrou na filial)", rem2.status === "CANCELADA", rem2.status);
  checar("e a lista mostra 'cancelada'", await p.evaluate((id) =>
    document.querySelector(`[data-transferencia="${id}"]`)?.innerText.includes("cancelada"), interna.id_envio));
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
  await api("DELETE", `/produtos/${prod.id}`, undefined, token);
  sql("    cur.execute('UPDATE locais_estoque SET ativo = false WHERE id = ANY(%s)', ([int(sys.argv[1]), int(sys.argv[2])],))", camaraF.id, secoM.id);
  sql("    cur.execute('UPDATE unidades SET ativo = false WHERE id = %s', (int(sys.argv[1]),))", F);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
