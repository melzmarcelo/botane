/**
 * Solicitação entre lojas POR ITEM, numa tela só (209, 11/12/2026, pedido do dono): a filial pede pelo quadro (o da
 * ordem de compra); a matriz marca e gera a remessa programada (data, quantidade a menos com o restante na ordem de
 * compra) e a ordem de compra; a remessa abre, mostra os pedidos, envia; o menu não tem mais "Remessa" e o endereço
 * antigo leva para a aba Remessas.
 *
 *    node scripts/verificar-solicitados.mjs     (API na 9200 e o Next na 3100 de pé)
 */
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
let ok = 0;
const falhas = [];
const checar = (nome, cond, detalhe = "") => {
  if (cond) { ok++; console.log(`  ok   ${nome}`); }
  else { falhas.push(nome); console.log(`  FALHA ${nome} ${typeof detalhe === "string" ? detalhe : JSON.stringify(detalhe)}`); }
};
const espera = (ms) => new Promise((x) => setTimeout(x, ms));

const r = await fetch(`${API}/auth/login`, { method: "POST", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ usuario: "admin@botane.com.br", senha: "botane123" }) });
const login = await r.json();
const api = async (metodo, caminho, corpo, unidade = 1) => {
  const x = await fetch(`${API}${caminho}`, { method: metodo, body: corpo ? JSON.stringify(corpo) : undefined,
    headers: { Authorization: `Bearer ${login.access_token}`, "X-Unidade": String(unidade), "Content-Type": "application/json" } });
  const t = await x.text();
  return [x.status, t ? JSON.parse(t) : null];
};

const marca = Date.now().toString().slice(-6);
const [, filial] = await api("POST", "/unidades", { nome: `Filial solic ${marca}`, apelido: `S${marca}` });
const F = filial.id;
const [, unidades] = await api("GET", "/unidades");
const M = unidades.find((u) => u.matriz).id;
const [, locais] = await api("GET", "/locais", null, M);
const origem = locais.find((l) => l.id_unidade === M && l.ativo !== false).id;
const prods = {};
for (const n of ["A", "B"]) {
  const [, p] = await api("POST", "/produtos", { nome: `SOLIC ${n} ${marca}`, tipo: "INSUMO", um_estoque: "KG", status: "ATIVO" });
  prods[n] = p.id;
  await api("POST", "/estoque/entradas", { id_produto: p.id, quantidade: 20, custo_unitario: 2, id_local: origem }, M);
}

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: true });
const erros = [];
let idRemessa = null;
try {
  const p = await navegador.newPage();
  await p.setViewport({ width: 1366, height: 1000 });
  p.on("pageerror", (e) => erros.push(String(e)));
  const entrar = async (loja, url) => {
    await p.goto(`${WEB}/login`, { waitUntil: "networkidle2", timeout: 90000 });
    await p.evaluate((a, rf, u) => {
      localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", rf);
      localStorage.setItem("botane.unidade", String(u));
    }, login.access_token, login.refresh_token, loja);
    await p.goto(`${WEB}${url}`, { waitUntil: "networkidle2", timeout: 180000 });
  };
  const clicarTexto = (sel, re) => p.evaluate((s, fonte) => {
    const b = [...document.querySelectorAll(s)].find((x) => new RegExp(fonte).test(x.textContent.trim()));
    b?.click();
    return !!b;
  }, sel, re.source);

  console.log("1. a filial pede pela Nova solicitação");
  await entrar(F, "/estoque/solicitacoes");
  await p.waitForSelector("#nova-solicitacao", { timeout: 60000 });
  checar("a página principal tem só os pedidos (o quadro saiu)", !(await p.$("#solic-form")) && !(await p.$("#solic-modo")));
  await p.click("#nova-solicitacao");
  await p.waitForFunction(() => location.pathname === "/estoque/solicitacoes/nova", { timeout: 30000 });
  await p.waitForSelector("#solic-modo-item", { timeout: 60000 });
  await p.click("#solic-modo-item");
  await p.waitForSelector("#solic-form", { timeout: 60000 });
  checar("o quadro tem as quatro perguntas da ordem de compra",
    await p.$eval("#solic-form", (f) => ["1. Qual produto?", "2. Quanto precisa?", "3. Para quando?", "4. Alguma observação?"]
      .every((t) => f.innerText.includes(t))));
  for (const [n, q] of [["A", "5"], ["B", "8"]]) {
    await p.click("#solic-produto", { clickCount: 3 });
    await p.type("#solic-produto", `SOLIC ${n} ${marca}`);
    await p.waitForFunction((t) => [...document.querySelectorAll('[role="option"], li button')].some((o) => o.textContent.includes(t)),
      { timeout: 30000 }, `SOLIC ${n} ${marca}`);
    await p.evaluate((t) => [...document.querySelectorAll('[role="option"], li button')].find((o) => o.textContent.includes(t)).click(),
      `SOLIC ${n} ${marca}`);
    await p.waitForFunction(() => document.querySelector("#solic-um")?.textContent.trim() === "KG", { timeout: 30000 });
    await p.click("#solic-quantidade", { clickCount: 3 });
    await p.type("#solic-quantidade", q);
    await p.click("#solic-adicionar");
    await p.waitForFunction(() => !document.querySelector("#solic-quantidade")?.value, { timeout: 30000 }).catch(() => {});
  }
  await p.goto(`${WEB}/estoque/solicitacoes?busca=${marca}`, { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForFunction((t) => document.querySelector("#solic-lista")?.innerText.includes(t), { timeout: 60000 }, `SOLIC B ${marca}`)
    .catch(() => {});
  const naFilial = await p.$eval("#solic-lista", (l) => l.innerText).catch(() => "");
  checar("os dois pedidos aparecem em Solicitados, aguardando", naFilial.includes(`SOLIC A ${marca}`)
    && naFilial.includes(`SOLIC B ${marca}`) && /aguardando/.test(naFilial), naFilial.slice(0, 300));
  checar("a filial não vê Gerar remessa", !(await p.$("#solic-remessa")));

  console.log("2. a matriz gera a remessa, com um a menos");
  await entrar(M, `/estoque/solicitacoes?busca=${marca}`);
  await p.waitForFunction((t) => document.querySelector("#solic-lista")?.innerText.includes(t), { timeout: 60000 }, `SOLIC B ${marca}`);
  checar("a matriz vê 'a atender'", await p.$eval("#solic-lista", (l) => /a atender/.test(l.innerText)));
  await p.click("#solic-todos");
  await p.waitForSelector("#solic-remessa", { timeout: 10000 });
  await p.click("#solic-remessa");
  await p.waitForSelector("#remessa-itens [data-remessa-qtd]", { timeout: 30000 });
  checar("a janela já vem com a data de hoje e o local com saldo",
    await p.$eval("#remessa-data", (d) => !!d.value) && await p.$$eval("[data-remessa-local]", (s) => s.every((x) => !!x.value)));
  // B: 8 pedidos, vão 5 → o restante (3) vai para a ordem de compra.
  const linhaB = await p.evaluateHandle((t) => [...document.querySelectorAll("[data-remessa-item]")].find((l) => l.innerText.includes(t)),
    `SOLIC B ${marca}`);
  const qtdB = await linhaB.$("[data-remessa-qtd]");
  // ⚠️ Limpar pelo próprio campo: o clique triplo nem sempre seleciona, e o "5" entrava no meio do "8,0000".
  await qtdB.evaluate((el) => { el.focus(); el.select(); });
  await p.keyboard.press("Backspace");
  await qtdB.type("5");
  await p.waitForSelector("[data-remessa-restante]", { timeout: 5000 });
  checar("a menos, pergunta o que fazer com o restante (comprar por padrão)",
    await p.$eval("[data-remessa-restante]", (s) => s.value === "COMPRAR" && /3 KG: comprar/.test(s.innerText)));
  await p.click("#remessa-gerar");
  await p.waitForFunction(() => location.search.includes("aba=REMESSAS"), { timeout: 30000 });
  await p.waitForSelector("#solic-remessas [data-remessa]", { timeout: 30000 });
  const lista = await p.$eval("#solic-remessas", (l) => l.innerText);
  checar("vai para a aba Remessas com a remessa programada", /programada/.test(lista), lista.slice(0, 200));
  idRemessa = await p.$eval("#solic-remessas [data-remessa]", (l) => Number(l.dataset.remessa));

  console.log("3. o restante aguardando compra");
  await clicarTexto("[data-aba-solicitados]", /^Aguardando compra/);
  await p.waitForFunction((t) => document.querySelector("#solic-lista")?.innerText.includes(t), { timeout: 30000 }, `SOLIC B ${marca}`)
    .catch(() => {});
  const aguardando = await p.$eval("#solic-lista", (l) => l.innerText).catch(() => "");
  checar("3 KG de B aguardando compra, com a anotação", /3 KG · SOLIC B/.test(aguardando) && /Aguardando compra/.test(aguardando),
    aguardando.slice(0, 300));
  // ⚠️ A lista da ordem aceita UM status por vez.
  const ordem = [];
  for (const st of ["A_COMPRAR", "AGUARDANDO"]) {
    const [, r] = await api("GET", `/ordens-compra?status=${st}&limite=200&busca=${encodeURIComponent(`SOLIC B ${marca}`)}`, null, M);
    if (Array.isArray(r)) ordem.push(...r);
  }
  checar("e a linha na ordem de compra da matriz", Array.isArray(ordem) && ordem.some((o) => /Para Filial solic/.test(o.observacao ?? "")),
    ordem);

  console.log("4. a remessa programada");
  await p.goto(`${WEB}/transferencias/${idRemessa}`, { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector("#remessa-programada", { timeout: 30000 });
  checar("mostra os pedidos que ela leva", await p.$$eval("[data-pedido-remessa]", (l) => l.length) === 2);
  await p.click("#programada-enviar");
  await p.waitForFunction(() => [...document.querySelectorAll('[role="dialog"] button')].some((b) => b.textContent.trim() === "Enviar"),
    { timeout: 10000 });
  await clicarTexto('[role="dialog"] button', /^Enviar$/);
  await p.waitForFunction(() => !document.querySelector("#remessa-programada"), { timeout: 30000 }).catch(() => {});
  checar("enviada, vira em trânsito", /em trânsito/.test(await p.$eval("main", (m) => m.innerText)));

  console.log("5. o caminho antigo e o menu");
  await p.goto(`${WEB}/transferencias`, { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForFunction(() => location.pathname === "/estoque/solicitacoes" && location.search.includes("REMESSAS"), { timeout: 30000 })
    .catch(() => {});
  checar("/transferencias leva para a aba Remessas", p.url().includes("/estoque/solicitacoes") && p.url().includes("REMESSAS"), p.url());
  checar("o menu não tem mais Remessa", !(await p.$('a[href="/transferencias"]')));
  checar("o botão do relatório de solicitados", await p.evaluate(() =>
    [...document.querySelectorAll("button")].some((b) => b.textContent.trim() === "Imprimir solicitados")));
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
  if (idRemessa) await api("POST", `/transferencias/${idRemessa}/cancelar`, {}, M);
  const [, pend] = await api("GET", `/solicitados?status=SOLICITADO&status=AGUARDANDO_COMPRA&busca=${marca}`, null, M);
  if (Array.isArray(pend) && pend.length) await api("POST", "/solicitados/cancelar", { ids: pend.map((x) => x.id), motivo: "teste" }, M);
  for (const id of Object.values(prods)) await api("DELETE", `/produtos/${id}`);
  await api("PUT", `/unidades/${F}`, { ativo: false });
}
console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
