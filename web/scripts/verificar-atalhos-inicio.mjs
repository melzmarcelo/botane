/**
 * Pedido do dono de 05/12/2026: favoritar telas, e elas ficam nos Atalhos do Início; "Personalizar"
 * mostra todas as telas disponíveis e deixa escolher até 10.
 *
 *    node scripts/verificar-atalhos-inicio.mjs     (API na 9200 e o Next na 3100 de pé)
 *
 * ⚠️ Grava a preferência `inicio:atalhos` do admin e devolve a de antes no `finally`.
 */
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
const CHAVE = "inicio:atalhos";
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
  const t = await r.text();
  return { status: r.status, dados: t ? JSON.parse(t) : null };
}
const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const { dados: antes } = await api("GET", `/preferencias/${CHAVE}`, undefined, token);
await api("DELETE", `/preferencias/${CHAVE}`, undefined, token);

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1280, height: 950 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login", { timeout: 120000 });
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);
  const atalhos = () => p.$$eval("#inicio-atalhos [data-atalho]", (l) => l.map((a) => a.getAttribute("data-atalho")));

  console.log("1. sem escolha, os atalhos de sempre");
  await p.goto(WEB + "/", { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector("#inicio-atalhos [data-atalho]", { timeout: 30000 }).catch(() => {});
  const padrao = await atalhos();
  checar("quatro atalhos do padrão", padrao.length === 4 && padrao[0] === "/compras", padrao);

  console.log("\n2. Personalizar: todas as telas, até 10");
  await p.click("#inicio-atalhos-personalizar");
  await p.waitForSelector("[data-atalho-opcao]", { timeout: 10000 });
  const opcoes = await p.$$eval("[data-atalho-opcao]", (l) => l.map((c) => c.getAttribute("data-atalho-opcao")));
  checar("a janela lista as telas do menu (muitas, sem o Início)", opcoes.length > 15 && !opcoes.includes("/"), opcoes.length);
  checar("as do padrão vêm marcadas, na ordem",
    JSON.stringify(await p.$$eval("[data-atalho-escolhido]", (l) => l.map((e) => e.getAttribute("data-atalho-escolhido")))) === JSON.stringify(padrao));
  // Tira todas e marca 10 novas.
  for (const h of padrao) await p.click(`[data-atalho-opcao="${h}"]`);
  const novas = opcoes.filter((h) => !padrao.includes(h)).slice(0, 11);
  for (const h of novas.slice(0, 10)) await p.click(`[data-atalho-opcao="${h}"]`);
  checar("a contagem chega a 10 de 10", (await p.$eval("#atalhos-contagem", (e) => e.textContent)).startsWith("10 de 10"));
  checar("a 11ª fica desabilitada", await p.$eval(`[data-atalho-opcao="${novas[10]}"]`, (c) => c.disabled && !c.checked));
  // Sobe a 2ª para o topo.
  await p.click(`[data-atalho-escolhido="${novas[1]}"] button[aria-label^="Subir"]`);
  await p.type("#atalhos-busca", "zzzz-nada");
  checar("a busca filtra", !(await p.$("[data-atalho-opcao]")));
  const resp = p.waitForResponse((r) => r.url().includes("/preferencias/inicio") && r.request().method() === "PUT");
  await p.click("#atalhos-salvar");
  checar("salvar grava", (await resp).status() === 200);
  await esperar(300);
  const salvos = await atalhos();
  const esperado = [novas[1], novas[0], ...novas.slice(2, 10)];
  checar("o quadro mostra as 10 escolhidas, na ordem", JSON.stringify(salvos) === JSON.stringify(esperado), { salvos, esperado });
  const { dados: noServidor } = await api("GET", `/preferencias/${CHAVE}`, undefined, token);
  checar("a escolha fica no servidor", JSON.stringify(noServidor.valor?.telas) === JSON.stringify(esperado));
  // 🔑 13/12/2026 (dono): "No atalho fica Emissão, emissão de que?" — o atalho leva o nome completo.
  const textos = await p.$$eval("#inicio-atalhos [data-atalho]", (l) => l.map((a) => a.textContent.replace(/\s+/g, " ").trim()));
  checar("nenhum atalho com o nome sozinho (Painel, Cadastro, Configuração…)",
    !textos.some((t) => ["Painel", "Cadastro", "Configuração", "Emissão", "Solicitação"].includes(t)), textos);
  checar("o atalho leva o grupo na frente (ex.: Compras › Painel)", textos.some((t) => t.includes("›")), textos);

  console.log("\n3. a estrela no topo de cada tela");
  await p.goto(WEB + padrao[0], { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector("#favoritar-tela", { timeout: 20000 }).catch(() => {});
  checar("a tela do menu tem a estrela, apagada", await p.$eval("#favoritar-tela", (b) => b.getAttribute("aria-pressed") === "false").catch(() => false));
  await p.click("#favoritar-tela");
  await esperar(800);
  checar("com 10, a estrela recusa a 11ª", (await api("GET", `/preferencias/${CHAVE}`, undefined, token)).dados.valor.telas.length === 10
    && await p.$eval("#favoritar-tela", (b) => b.getAttribute("aria-pressed") === "false"));
  await p.goto(WEB + esperado[0], { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector("#favoritar-tela", { timeout: 20000 }).catch(() => {});
  checar("numa favorita, a estrela acesa", await p.$eval("#favoritar-tela", (b) => b.getAttribute("aria-pressed") === "true").catch(() => false));
  await p.click("#favoritar-tela");
  await p.waitForFunction(() => document.querySelector("#favoritar-tela")?.getAttribute("aria-pressed") === "false", { timeout: 10000 }).catch(() => {});
  await p.goto(WEB + padrao[0], { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector("#favoritar-tela", { timeout: 20000 });
  await p.click("#favoritar-tela");
  await p.waitForFunction(() => document.querySelector("#favoritar-tela")?.getAttribute("aria-pressed") === "true", { timeout: 10000 }).catch(() => {});
  const { dados: depois } = await api("GET", `/preferencias/${CHAVE}`, undefined, token);
  checar("tirar uma e favoritar outra muda a lista (a nova no fim)",
    !depois.valor.telas.includes(esperado[0]) && depois.valor.telas.at(-1) === padrao[0], depois.valor.telas);
  await p.goto(WEB + "/produtos/novo", { waitUntil: "networkidle2", timeout: 120000 });
  await esperar(500);
  checar("tela que não é do menu (cadastro novo) não tem estrela", !(await p.$("#favoritar-tela")));
  await p.goto(WEB + "/", { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector("#inicio-atalhos [data-atalho]", { timeout: 20000 });
  checar("o Início mostra a favorita nova", (await atalhos()).includes(padrao[0]));
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
  if (antes?.valor) await api("PUT", `/preferencias/${CHAVE}`, { valor: antes.valor }, token);
  else await api("DELETE", `/preferencias/${CHAVE}`, undefined, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
