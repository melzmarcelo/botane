/**
 * Três pedidos do dono de 03/12/2026, na tela:
 * 1. "Desenvolvido por Marcelo Melz", discreto, no pé do SITE do cliente (reserva e catálogo) — não no sistema;
 * 2. Contas a pagar: lançar só com o NOME de quem recebe, sem pessoa do cadastro (179);
 * 3. Administração ▸ Liberação de telas (180): só o programador vê; desligar o Patrimônio tira a tela do menu e
 *    da busca, e a rota passa a recusar; religar devolve.
 * A regra do servidor está em `smoke_liberacao.py` e `smoke_contas_pagar.py`.
 *
 *    node scripts/verificar-liberacao.mjs     (API na 9200 e o Next na 3100 de pé)
 *
 * ⚠️ Religa TUDO no fim (e no `finally`): tela desligada deixada para trás quebraria a bateria inteira.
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

async function api(metodo, caminho, corpo, token) {
  const r = await fetch(API + caminho, {
    method: metodo,
    headers: { "Content-Type": "application/json", "X-Unidade": "1", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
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

// Um administrador comum, para ver que ele NÃO enxerga a Liberação.
const { dados: papeis } = await api("GET", "/papeis", undefined, token);
const adm = papeis.find((p) => p.nome === "Administrador");
const emailComum = `libweb${MARCA}@teste.botane`;
const { dados: comum } = await api("POST", "/usuarios", {
  nome: `Admin comum ${MARCA}`, email: emailComum, senha: "Teste#12345", papeis: [{ id_papel: adm.id, id_unidade: null }],
}, token);
const { dados: loginComum } = await api("POST", "/auth/login", { email: emailComum, senha: "Teste#12345" });

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1366, height: 950 } });
let idConta = null;
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  const entrar = async (sessao, rota) => {
    await p.goto(WEB + "/login");
    await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                     sessao.access_token, sessao.refresh_token);
    await p.goto(WEB + rota, { waitUntil: "networkidle2", timeout: 120000 });
  };

  console.log("1. o crédito no site do cliente (reserva e catálogo), não no sistema");
  await p.goto(WEB + "/portal", { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector("#credito", { timeout: 30000 }).catch(() => {});
  const credito = await p.evaluate(() => {
    const e = document.querySelector("#credito");
    if (!e) return null;
    const r = e.getBoundingClientRect();
    const abas = document.querySelector("#abas");
    return { texto: e.textContent.trim(), visivel: r.height > 0 && r.width > 0, fonte: parseFloat(getComputedStyle(e).fontSize),
             naBarra: !!abas?.contains(e), traco: getComputedStyle(e).borderTopStyle === "solid",
             embaixoDosBotoes: r.top >= (abas?.querySelector(".abas-botoes")?.getBoundingClientRect().bottom ?? 1e9) - 1 };
  });
  checar("o site diz Desenvolvido por Marcelo Melz", credito?.texto === "Desenvolvido por Marcelo Melz", credito);
  checar("dentro da barra das abas, embaixo dos botões, com um traço", credito?.naBarra && credito.embaixoDosBotoes && credito.traco, credito);
  checar("visível e discreto (letra até 12 px)", credito?.visivel && credito.fonte <= 12, credito);
  await entrar(login, "/");
  await p.waitForSelector("#barra-inferior", { timeout: 30000 });
  checar("o sistema não tem o crédito", !(await p.evaluate(() => document.body.textContent.includes("Desenvolvido por"))));

  console.log("\n2. conta a pagar só com o nome");
  await entrar(login, "/financeiro/pagar");
  await p.waitForSelector("#pagar-nova", { timeout: 30000 });
  await p.click("#pagar-nova");
  await p.waitForSelector("#conta-sem-cadastro", { timeout: 10000 });
  await p.click("#conta-salvar");
  await p.waitForFunction(() => document.body.textContent.includes("Escolha a pessoa"), { timeout: 5000 }).catch(() => {});
  checar("sem ninguém, pede a pessoa", await p.evaluate(() => document.body.textContent.includes("Escolha a pessoa")));
  await p.click("#conta-sem-cadastro");
  await p.waitForSelector("#conta-pessoa-nome", { timeout: 5000 });
  checar("o link troca a busca do cadastro por um campo de nome", !(await p.$("#conta-pessoa")));
  await p.type("#conta-pessoa-nome", `Chaveiro web ${MARCA}`);
  await p.type("#conta-descricao", "cópia de chave");
  await p.click("#conta-valor", { clickCount: 3 });
  await p.type("#conta-valor", "42,50");
  await p.click("#conta-salvar");
  await p.waitForFunction((m) => document.body.textContent.includes(`Chaveiro web ${m}`), { timeout: 15000 }, MARCA).catch(() => {});
  checar("lança, e a lista mostra o nome escrito",
    await p.evaluate((m) => document.body.textContent.includes(`Chaveiro web ${m}`), MARCA));
  idConta = Number(sql("    cur.execute('SELECT id FROM contas_pagar WHERE pessoa_nome = %s', (sys.argv[1],)); r = cur.fetchone(); print(r['id'] if r else 0)",
                       `Chaveiro web ${MARCA}`)) || null;
  checar("e grava sem pessoa do cadastro", !!idConta);

  console.log("\n3. a liberação de telas");
  await entrar(loginComum, "/");
  await p.waitForSelector("#barra-inferior", { timeout: 30000 });
  checar("o administrador comum NÃO tem a Liberação no menu",
    !(await p.evaluate(() => !!document.querySelector('a[href="/liberacao"]'))));
  await entrar(login, "/liberacao");
  await p.waitForSelector('[data-tela-liberacao="/patrimonio"] input', { timeout: 30000 });
  checar("o programador tem a Liberação no menu", await p.evaluate(() => !!document.querySelector('a[href="/liberacao"]')));
  checar("a tela mostra os grupos do menu",
    await p.evaluate(() => document.querySelectorAll("[data-grupo-liberacao]").length) >= 8);
  checar("e não oferece a si mesma (não se desliga)",
    !(await p.evaluate(() => !!document.querySelector('[data-tela-liberacao="/liberacao"]'))));
  await p.click('[data-tela-liberacao="/patrimonio"] input');
  await p.waitForSelector("#liberacao-chaves", { timeout: 5000 }).catch(() => {});
  const chaves = await p.evaluate(() => document.querySelector("#liberacao-chaves")?.textContent ?? "");
  checar("desmarcar o Patrimônio lista as permissões que deixam de valer (com a da conferência)",
    chaves.includes("patrimonio.ver") && chaves.includes("patrimonio.conferir"), chaves.slice(0, 400));
  await p.click("#liberacao-salvar");
  await p.waitForFunction(() => document.body.textContent.includes("Liberação salva"), { timeout: 15000 }).catch(() => {});
  checar("salva", await p.evaluate(() => document.body.textContent.includes("Liberação salva")));
  await p.waitForFunction(() => !document.querySelector('aside a[href="/patrimonio"]'), { timeout: 10000 }).catch(() => {});
  checar("o Patrimônio sai do menu na hora", !(await p.evaluate(() => !!document.querySelector('aside a[href="/patrimonio"]'))));
  const { status } = await api("GET", "/patrimonio", undefined, token);
  checar("e a rota passa a recusar (403)", status === 403, status);
  await p.keyboard.down("Control"); await p.keyboard.press("k"); await p.keyboard.up("Control");
  await p.waitForSelector('[role="dialog"] input', { timeout: 5000 }).catch(() => {});
  await p.type('[role="dialog"] input', "patrim").catch(() => {});
  await new Promise((r) => setTimeout(r, 400));
  checar("nem a busca de telas acha o Patrimônio",
    !(await p.evaluate(() => [...document.querySelectorAll('[role="dialog"] li')].some((l) => /Patrimônio/.test(l.textContent)))));
  await p.keyboard.press("Escape");
  await p.goto(WEB + "/liberacao", { waitUntil: "networkidle2" });
  await p.waitForSelector("#liberacao-tudo", { timeout: 30000 });
  await p.click("#liberacao-tudo");
  await p.click("#liberacao-salvar");
  await p.waitForFunction(() => document.body.textContent.includes("todas as telas liberadas"), { timeout: 15000 }).catch(() => {});
  checar("Ligar tudo + Salvar religa", await p.evaluate(() => document.body.textContent.includes("todas as telas liberadas")));
  checar("e a rota volta", (await api("GET", "/patrimonio", undefined, token)).status === 200);
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
  await api("PUT", "/licenca", { telas_desligadas: [], chaves_desligadas: [] }, token);
  if (idConta) sql("    cur.execute('DELETE FROM contas_pagar WHERE id = %s', (int(sys.argv[1]),))", idConta);
  if (comum?.id) sql("    cur.execute('UPDATE usuarios SET ativo = false WHERE id = %s', (int(sys.argv[1]),))", comum.id);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
