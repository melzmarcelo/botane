/**
 * Vales ▸ Usar vale (173): o caixa digita o código, vê o saldo, dá baixa com o cupom, vê o histórico e
 * estorna. As regras são de `api/tests/smoke_vales_emissao.py` (seção 11); aqui se confere a TELA.
 *
 *    node scripts/verificar-vales-uso.mjs     (API na 9200 e o Next na 3100 de pé)
 *    BOTANE_API e BOTANE_WEB trocam os endereços.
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

/** SQL pela própria API (o `get_cursor` lê o `api/.env`); devolve o que o Python imprimir. */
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
  nome: `Vale uso ${MARCA}`, vigencia_de: ontem, vigencia_ate: null, valores: [100], validade_meses: 6,
  campos: [{ campo: "VALOR", x: 25, y: 10, largura: 50, tamanho: 8 },
           { campo: "CODIGO", x: 25, y: 60, largura: 50, tamanho: 6 }],
}, token);
if (stModelo !== 201) { console.log("não criou o modelo:", stModelo, modelo); process.exit(1); }

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1300, height: 950 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login");
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);
  const png = Buffer.from(await p.evaluate(() => {
    const c = document.createElement("canvas");
    c.width = 900; c.height = 600;
    c.getContext("2d").fillRect(0, 0, 10, 10);
    return c.toDataURL("image/png").split(",")[1];
  }), "base64");
  const form = new FormData();
  form.append("arquivo", new Blob([png], { type: "image/png" }), "arte.png");
  await api("POST", `/vales/modelos/${modelo.id}/imagem`, undefined, token, form);
  const { dados: vale } = await api("POST", "/vales/emissoes", { id_modelo: modelo.id, valor: 100, presenteia: null,
                                                                 recebe: `Rita ${MARCA}`, chave: `uso-${MARCA}-0000000000` }, token);
  await api("POST", `/vales/emissoes/${vale.id}/confirmar`, { forma_pagamento: "PIX" }, token);
  const codigo = sql("    cur.execute('SELECT codigo FROM vales WHERE id = %s', (int(sys.argv[1]),)); print(cur.fetchone()['codigo'])", vale.id);
  checar("o vale de teste está pago e tem código", /^[2-9A-Z]{4}-[2-9A-Z]{4}-[2-9A-Z]{4}$/.test(codigo), codigo);

  console.log("1. consultar pelo código");
  await p.goto(`${WEB}/vales/uso`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#uso-codigo", { timeout: 30000 });
  checar("o menu tem Vales ▸ Usar vale", !!(await p.$('a[href="/vales/uso"]')));
  checar("o campo do código já vem com o cursor", await p.evaluate(() => document.activeElement?.id === "uso-codigo"));
  await p.type("#uso-codigo", codigo.toLowerCase().replaceAll("-", ""));
  checar("o código se formata enquanto digita", await p.$eval("#uso-codigo", (i) => i.value) === codigo);
  await p.click("#uso-consultar");
  await p.waitForSelector("#uso-ficha", { timeout: 10000 });
  checar("mostra o saldo inteiro, para quem é e que pode usar",
    (await p.$eval("#uso-saldo", (e) => e.textContent)).includes("100,00")
    && (await p.$eval("#uso-ficha", (e) => e.textContent)).includes(`Rita ${MARCA}`)
    && (await p.$eval("#uso-ficha", (e) => e.textContent)).includes("pode usar"));
  checar("sem baixas, o histórico diz que está inteiro", !!(await p.$("#uso-sem-historico")));

  console.log("\n2. dar baixa parcial, com o cupom");
  checar("sem valor, o botão fica desligado", await p.$eval("#uso-baixar", (b) => b.disabled));
  await p.click("#uso-tudo");
  checar("'Usar tudo' preenche o saldo", /100,00/.test(await p.$eval("#uso-baixa", (f) => f.querySelector("input")?.value ?? "")));
  // Troca para 30: o CampoMoeda apaga um algarismo por vez.
  await p.click("#uso-baixa input");
  for (let i = 0; i < 12; i++) await p.keyboard.press("Backspace");
  await p.keyboard.type("3000");
  // 🔑 214 (14/12/2026, dono): o cupom é opcional — com o valor, o botão já liga.
  checar("sem o cupom, o botão já liga (o cupom é opcional)", !(await p.$eval("#uso-baixar", (b) => b.disabled)));
  await p.type("#uso-cupom", `C${MARCA}`);
  checar("o botão diz o valor da baixa", /30,00/.test(await p.$eval("#uso-baixar", (b) => b.textContent)));
  await p.click("#uso-baixar");
  await p.waitForFunction(() => /Baixa de/.test(document.body.innerText), { timeout: 10000 }).catch(() => {});
  checar("baixa feita: saldo 70", (await p.$eval("#uso-saldo", (e) => e.textContent)).includes("70,00"));
  const linha = await p.$eval('#uso-historico tr[data-tipo="BAIXA"]', (tr) => tr.textContent).catch(() => "");
  checar("o histórico mostra a baixa com o cupom, o saldo depois e a conferência do PDV",
    linha.includes(`C${MARCA}`) && linha.includes("70,00") && /ainda não importado/.test(linha), linha);
  checar("o formulário limpa para a próxima baixa", (await p.$eval("#uso-cupom", (i) => i.value)) === "");

  console.log("\n3. estornar");
  await p.click('#uso-historico [data-acao="estornar"]');
  await p.waitForSelector("#estorno-motivo", { timeout: 10000 });
  await p.type("#estorno-motivo", "valor errado");
  await p.click("#estorno-gravar");
  await p.waitForFunction(() => /Baixa estornada/.test(document.body.innerText), { timeout: 10000 }).catch(() => {});
  checar("o saldo volta a 100", (await p.$eval("#uso-saldo", (e) => e.textContent)).includes("100,00"));
  checar("a baixa fica riscada e o estorno aparece com o motivo",
    (await p.$eval('#uso-historico tr[data-tipo="BAIXA"]', (tr) => tr.className)).includes("line-through")
    && (await p.$eval('#uso-historico tr[data-tipo="ESTORNO"]', (tr) => tr.textContent)).includes("valor errado"));
  checar("e não se estorna de novo", !(await p.$('#uso-historico [data-acao="estornar"]')));

  console.log("\n3b. vencido não aceita baixa; com permissão, ajusta o vencimento");
  sql("    cur.execute('UPDATE vales SET validade = current_date - 1 WHERE id = %s', (int(sys.argv[1]),))", vale.id);
  await p.click("#uso-consultar");
  await p.waitForFunction(() => /venceu/.test(document.querySelector("#uso-bloqueio")?.textContent ?? ""), { timeout: 10000 }).catch(() => {});
  checar("vencido: diz que venceu e some o formulário de baixa",
    /venceu/.test(await p.$eval("#uso-bloqueio", (e) => e.textContent).catch(() => "")) && !(await p.$("#uso-baixa")));
  await p.click("#uso-ajustar-validade");
  await p.waitForSelector("#validade-nova", { timeout: 10000 });
  const daqui30 = new Date(Date.now() + 30 * 86400000).toISOString().slice(0, 10);
  // Campo de data controlado pelo React: troca o valor pelo setter nativo e avisa.
  await p.$eval("#validade-nova", (i, v) => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(i, v);
    i.dispatchEvent(new Event("input", { bubbles: true }));
  }, daqui30);
  await p.type("#validade-motivo", "cliente viajou");
  await p.click("#validade-gravar");
  await p.waitForFunction(() => /Vencimento ajustado/.test(document.body.innerText), { timeout: 10000 }).catch(() => {});
  const [a, m, d] = daqui30.split("-");
  checar("ajustado: a data nova aparece e o vale volta a poder usar",
    (await p.$eval("#uso-validade", (e) => e.textContent)).includes(`${d}/${m}/${a}`) && !!(await p.$("#uso-baixa")));
  checar("o ajuste fica listado no vale, com o motivo",
    (await p.$eval("#uso-ajustes", (e) => e.textContent).catch(() => "")).includes("cliente viajou"));

  console.log("\n4. código errado e outro vale");
  await p.click("#uso-outro");
  await esperar(200);
  checar("'Outro vale' limpa a tela", !(await p.$("#uso-ficha")) && (await p.$eval("#uso-codigo", (i) => i.value)) === "");
  await p.type("#uso-codigo", "2222-2222-2222");
  await p.click("#uso-consultar");
  await p.waitForFunction(() => /Nenhum vale com este código/.test(document.body.innerText), { timeout: 10000 }).catch(() => {});
  checar("código que não existe: avisa", /Nenhum vale com este código/.test(await p.evaluate(() => document.body.innerText)));

  console.log("\n5. o relatório dos vales emitidos e usados");
  await p.waitForFunction(() => [...document.querySelectorAll("button")].some((b) => b.textContent.trim() === "Relatório"),
                          { timeout: 10000 }).catch(() => {});
  await p.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "Relatório")?.click());
  await p.waitForFunction(() => /Vales emitidos e usados/.test(document.body.innerText), { timeout: 10000 }).catch(() => {});
  checar("o botão Relatório abre a janela do relatório dos vales",
    /Vales emitidos e usados/.test(await p.evaluate(() => document.body.innerText)));

  checar("nenhum erro de JavaScript na tela", !erros.length, erros);
} finally {
  await navegador.close();
  sql("    cur.execute('DELETE FROM vale_baixas WHERE id_vale IN (SELECT id FROM vales WHERE id_modelo = %s)', (int(sys.argv[1]),))\n"
      + "    cur.execute('DELETE FROM vale_validades WHERE id_vale IN (SELECT id FROM vales WHERE id_modelo = %s)', (int(sys.argv[1]),))\n"
      + "    cur.execute('DELETE FROM vales WHERE id_modelo = %s', (int(sys.argv[1]),))", modelo.id);
  await api("DELETE", `/vales/modelos/${modelo.id}`, undefined, token);
  if (!parametros.reservas_ligado) await api("PUT", "/unidades/1/parametros", { reservas_ligado: false }, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
for (const f of falhas) console.log("  -", f);
process.exit(falhas.length ? 1 : 0);
