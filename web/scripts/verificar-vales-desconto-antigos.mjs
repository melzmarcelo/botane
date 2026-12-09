/**
 * Vales (177): o desconto no cadastro do modelo ("vale de R$ 100, pague R$ 90") e o cadastro dos vales
 * ANTIGOS, com o código de antes do sistema. As regras estão em `api/tests/smoke_vales_desconto_antigos.py`;
 * aqui se confere a TELA.
 *
 *    node scripts/verificar-vales-desconto-antigos.mjs     (API na 9200 e o Next na 3100 de pé)
 */
import { execFileSync } from "node:child_process";
import path from "node:path";
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
const MARCA = String(Date.now()).slice(-6);
const CODIGO_ANTIGO = `ANT-${MARCA}`;
let ok = 0;
const falhas = [];
const checar = (nome, cond, detalhe = "") => {
  if (cond) { ok++; console.log(`  ok   ${nome}`); }
  else { falhas.push(nome); console.log(`  FALHA ${nome} ${typeof detalhe === "string" ? detalhe : JSON.stringify(detalhe)}`); }
};
const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

async function api(metodo, caminho, corpo, token, bruto) {
  const r = await fetch(API + caminho, {
    method: metodo,
    headers: { ...(bruto ? {} : { "Content-Type": "application/json" }), "X-Unidade": "1",
               ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: bruto ?? (corpo === undefined ? undefined : JSON.stringify(corpo)),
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

const ontem = new Date(Date.now() - 86400000).toISOString().slice(0, 10);
const { status: stModelo, dados: modelo } = await api("POST", "/vales/modelos", {
  nome: `Vale desconto ${MARCA}`, vigencia_de: ontem, vigencia_ate: null, valores: [50, 100], validade_meses: 6,
  campos: [{ campo: "VALOR", x: 25, y: 10, largura: 50, tamanho: 8 },
           { campo: "CODIGO", x: 25, y: 60, largura: 50, tamanho: 6 }],
}, token);
if (stModelo !== 201) { console.log("não criou o modelo:", stModelo, modelo); process.exit(1); }

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1400, height: 1000 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login");
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);
  const png = Buffer.from(await p.evaluate(() => {
    const c = document.createElement("canvas");
    c.width = 1200; c.height = 800;
    const x = c.getContext("2d");
    x.fillStyle = "#f6ebdf";
    x.fillRect(0, 0, 1200, 800);
    return c.toDataURL("image/png").split(",")[1];
  }), "base64");
  const form = new FormData();
  form.append("arquivo", new Blob([png], { type: "image/png" }), "arte.png");
  await api("POST", `/vales/modelos/${modelo.id}/imagem`, undefined, token, form);
  const clicarBotao = (texto) => p.evaluate((t) => {
    const b = [...document.querySelectorAll("button")].find((x) => x.textContent.trim() === t);
    if (b) b.click();
    return !!b;
  }, texto);

  console.log("1. o desconto no cadastro do modelo");
  await p.goto(`${WEB}/vales/${modelo.id}`, { waitUntil: "networkidle2" });
  await p.waitForSelector('[data-desconto="PERCENTUAL"]', { timeout: 30000 });
  await p.click('[data-desconto="PERCENTUAL"]');
  await p.waitForSelector("#vale-desconto", { timeout: 5000 });
  await p.type("#vale-desconto", "10");
  await p.waitForSelector("#precos-com-desconto", { timeout: 5000 }).catch(() => {});
  const previa = await p.$eval("#precos-com-desconto", (e) => e.textContent).catch(() => "");
  checar("a prévia mostra quanto se paga: 100 → 90 e 50 → 45",
    /100,00.*paga\s*R\$\s*90,00/.test(previa.replace(/\u00a0/g, " ")) && /45,00/.test(previa), previa);
  await clicarBotao("Gravar");
  await esperar(1500);
  const gravado = sql("    cur.execute('SELECT desconto_tipo, desconto FROM vale_modelos WHERE id = %s', (int(sys.argv[1]),)); r = cur.fetchone(); print(r['desconto_tipo'], float(r['desconto'] or 0))", modelo.id);
  checar("gravado no modelo: 10%", gravado === "PERCENTUAL 10.0", gravado);

  console.log("\n2. na emissão");
  await p.goto(`${WEB}/vales/emissao`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#emitir-vale", { timeout: 30000 });
  await p.click("#emitir-vale");
  await p.waitForSelector("#emitir-modelo", { timeout: 10000 });
  await p.select("#emitir-modelo", String(modelo.id));
  await p.waitForSelector('[data-valor="100"]', { timeout: 10000 });
  checar("o botão do valor diz quanto se paga (paga R$ 90,00)",
    /paga\s*R\$\s*90,00/.test((await p.$eval('[data-valor="100"]', (b) => b.textContent)).replace(/\u00a0/g, " ")));
  await p.click('[data-valor="100"]');
  // 🔑 199 (08/12/2026): a escolha do cartão é obrigatória no balcão.
  await p.click('#emitir-cartao [data-cartao="ONLINE"]');
  await p.click("#emitir-gravar");
  await p.waitForFunction(() => /Vale emitido/.test(document.body.innerText), { timeout: 15000 }).catch(() => {});
  await p.waitForSelector('[data-emitido][data-situacao="AGUARDANDO"] [data-acao="confirmar"]', { timeout: 15000 });
  await p.click('[data-emitido][data-situacao="AGUARDANDO"] [data-acao="confirmar"]');
  await p.waitForSelector("#confirmar-pago input", { timeout: 10000 });
  const pagoSugerido = await p.$eval("#confirmar-pago input", (i) => i.value);
  checar("a confirmação já vem com o valor pago de R$ 90,00", /90,00/.test(pagoSugerido), pagoSugerido);
  await p.keyboard.press("Escape");
  await clicarBotao("Voltar");

  console.log("\n3. cadastrar um vale antigo");
  await esperar(500);
  await p.waitForSelector("#cadastrar-antigo", { timeout: 10000 });
  await p.click("#cadastrar-antigo");
  await p.waitForSelector("#antigo-modelo", { timeout: 10000 });
  await p.select("#antigo-modelo", String(modelo.id));
  await p.type("#antigo-codigo", CODIGO_ANTIGO.toLowerCase());
  await p.type("#antigo-valor input", "15000");
  await p.type("#antigo-usado input", "4000");
  const doisMeses = new Date(Date.now() - 60 * 86400000);
  const ddmmaaaa = `${String(doisMeses.getDate()).padStart(2, "0")}${String(doisMeses.getMonth() + 1).padStart(2, "0")}${doisMeses.getFullYear()}`;
  await p.click("#antigo-vendido");
  await p.keyboard.type(ddmmaaaa);
  await esperar(300);
  const validadeSugerida = await p.$eval("#antigo-validade", (i) => i.value);
  checar("o vencimento já vem sugerido (a venda + 6 meses)", /^\d{4}-\d{2}-\d{2}$/.test(validadeSugerida), validadeSugerida);
  checar("mostra o saldo que vai ficar (R$ 110,00)",
    /110,00/.test(await p.$eval("#form-vale-antigo", (f) => f.textContent)));
  await p.type("#antigo-presenteia", `Cliente antigo ${MARCA}`);
  await p.click("#antigo-gravar-outro");
  await p.waitForFunction(() => /Gravado:/.test(document.body.innerText), { timeout: 15000 }).catch(() => {});
  checar("'gravar e cadastrar outro' grava e deixa a janela aberta, com o código limpo",
    !!(await p.$("#antigo-codigo")) && (await p.$eval("#antigo-codigo", (i) => i.value)) === "");
  await clicarBotao("Voltar");
  await p.select("#filtro-origem", "ANTIGO");
  await p.waitForFunction((m) => [...document.querySelectorAll('[data-origem="ANTIGO"]')].some((c) => c.textContent.includes(m)),
                          { timeout: 15000 }, `Cliente antigo ${MARCA}`).catch(() => {});
  const cartao = await p.evaluate((m) => [...document.querySelectorAll('[data-origem="ANTIGO"]')]
    .find((c) => c.textContent.includes(m))?.textContent ?? "", `Cliente antigo ${MARCA}`);
  checar("na lista: 'antes do sistema', pago, com o saldo de R$ 110,00",
    /antes do sistema/.test(cartao) && /saldo\s*R\$\s*110,00/.test(cartao.replace(/\u00a0/g, " ")), cartao);

  console.log("\n4. no caixa");
  await p.goto(`${WEB}/vales/uso`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#uso-codigo", { timeout: 30000 });
  await p.type("#uso-codigo", CODIGO_ANTIGO);
  await p.click("#uso-consultar");
  await p.waitForFunction(() => /110,00/.test(document.body.innerText), { timeout: 15000 }).catch(() => {});
  const ficha = await p.evaluate(() => document.body.innerText);
  checar("o caixa acha o antigo pelo código de antes: saldo R$ 110,00, pode usar, 'antes do sistema'",
    /110,00/.test(ficha) && /pode usar/.test(ficha) && /antes do sistema/.test(ficha), ficha.slice(0, 400));

  checar("nenhum erro de JavaScript nas telas", !erros.length, erros);
} finally {
  await navegador.close();
  sql("    ids = [r['id'] for r in (cur.execute('SELECT id FROM vales WHERE id_modelo = %s', (int(sys.argv[1]),)) or cur.fetchall())]\n"
      + "    cur.execute('DELETE FROM vale_baixas WHERE id_vale = ANY(%s)', (ids,))\n"
      + "    cur.execute('DELETE FROM vales WHERE id = ANY(%s)', (ids,))", modelo.id);
  await api("DELETE", `/vales/modelos/${modelo.id}`, undefined, token);
  if (!parametros.reservas_ligado) await api("PUT", "/unidades/1/parametros", { reservas_ligado: false }, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
