/**
 * Estoque ▸ Solicitações entre lojas (178, 03/12/2026): a filial pede pela tela (com a multisseleção), a matriz
 * monta a remessa (origem perguntada, "não vai", outro local, produto acrescentado) e o que fica vira as pendências.
 * A regra do servidor está em `smoke_solicitacoes.py`.
 *
 *    node scripts/verificar-solicitacoes.mjs     (API na 9200 e o Next na 3100 de pé)
 *    FOTOS=<pasta> guarda as telas.
 *
 * ⚠️ Cria uma filial e a DESATIVA no fim: filial de teste ativa muda a barra e a ficha do produto (10b0).
 */
import { execFileSync } from "node:child_process";
import path from "node:path";
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
const FOTOS = process.env.FOTOS;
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
const saldo = (p, l) => sql("    cur.execute('SELECT quantidade FROM estoque_saldos WHERE id_produto = %s AND id_local = %s', (int(sys.argv[1]), int(sys.argv[2]))); r = cur.fetchone(); print(float(r['quantidade']) if r else 0.0)", p, l);

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const { dados: filial } = await api("POST", "/unidades", { nome: `Filial pede ${MARCA}`, apelido: `P${MARCA}` }, token);
const F = filial.id;
const { dados: locaisF } = await api("GET", "/locais", undefined, token, F);
const destinoF = locaisF[0].id;
const local = async (nome) => (await api("POST", "/locais", { nome: `${nome} pede ${MARCA}`, tipo: "SECO" }, token)).dados.id;
const camara = await local("Camara");
const seco = await local("Seco");
const produto = async (nome) => (await api("POST", "/produtos", { nome: `${nome} pede ${MARCA}`, tipo: "INSUMO", um_estoque: "KG", status: "ATIVO" }, token)).dados.id;
const farinha = await produto("Farinha");
const acucar = await produto("Acucar");
const ovos = await produto("Ovos");
const sal = await produto("Sal");
for (const [p, l, q] of [[farinha, camara, 10], [acucar, camara, 4], [acucar, seco, 6], [ovos, seco, 30], [sal, seco, 5]]) {
  await api("POST", "/estoque/entradas", { id_produto: p, quantidade: q, custo_unitario: 2, id_local: l }, token);
}

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1366, height: 950 } });
let idSol = null;
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  const loja = async (u, rota) => {
    await p.goto(WEB + "/login");
    await p.evaluate((a, r, x) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", String(x)); },
                     login.access_token, login.refresh_token, u);
    await p.goto(WEB + rota, { waitUntil: "networkidle2", timeout: 120000 });
  };
  const clicarTexto = (sel, re) => p.evaluate((s, r) => {
    const b = [...document.querySelectorAll(s)].find((x) => new RegExp(r).test(x.textContent.trim()));
    b?.scrollIntoView({ block: "center" }); b?.click(); return !!b;
  }, sel, re.source);

  console.log("1. a filial pede (com a multisseleção)");
  await loja(F, "/estoque/solicitacoes");
  await p.waitForSelector("#nova-solicitacao", { timeout: 30000 });
  checar("o menu tem Solicitações entre lojas",
    await p.evaluate(() => !!document.querySelector('a[href="/estoque/solicitacoes"]')));
  await p.click("#nova-solicitacao");
  await p.waitForSelector("#sol-destino", { timeout: 30000 });
  const forn = await p.$eval("#sol-fornecedora", (s) => s.options[s.selectedIndex]?.textContent ?? "");
  checar("pede para a matriz, que já vem escolhida", /matriz/.test(forn), forn);
  await p.select("#sol-destino", String(destinoF));
  await p.click('button[aria-label="Buscar produto"]');
  await p.waitForSelector('[role="dialog"] input.campo', { timeout: 10000 });
  await p.type('[role="dialog"] input.campo', `pede ${MARCA}`);
  await p.waitForFunction((m) => [...document.querySelectorAll('[role="dialog"] label')]
    .filter((l) => l.textContent.toUpperCase().includes(m)).length === 4, { timeout: 15000 }, `PEDE ${MARCA}`).catch(() => {});
  // Marca farinha, açúcar e ovos (o sal a matriz vai acrescentar).
  await p.evaluate(() => [...document.querySelectorAll('[role="dialog"] label')]
    .filter((l) => !/SAL /.test(l.textContent.toUpperCase())).forEach((l) => l.querySelector("input").click()));
  await clicarTexto('[role="dialog"] button', /^Acrescentar/);
  await p.waitForFunction(() => document.querySelectorAll("#sol-itens [data-sol-item]").length === 3, { timeout: 10000 }).catch(() => {});
  checar("três produtos de uma vez", (await p.$$("#sol-itens [data-sol-item]")).length === 3);
  for (const [id, q] of [[farinha, "5"], [acucar, "8"], [ovos, "12"]]) await p.type(`[data-sol-qtd="${id}"]`, q);
  const botao = await p.$eval("#sol-enviar", (b) => b.textContent.trim());
  checar("o botão conta os itens", botao === "Solicitar 3 itens", botao);
  if (FOTOS) await p.screenshot({ path: path.join(FOTOS, "solicitacao-nova.png"), fullPage: true });
  await p.click("#sol-enviar");
  await p.waitForSelector("#sol-resumo", { timeout: 5000 });
  await clicarTexto("button", /^Enviar$/);
  await p.waitForFunction(() => /\/estoque\/solicitacoes\/\d+$/.test(location.pathname), { timeout: 15000 }).catch(() => {});
  idSol = Number(p.url().split("/").pop());
  await p.waitForSelector("#sol-cabecalho", { timeout: 15000 }).catch(() => {});
  checar("enviada: abre a solicitação, aguardando a matriz",
    idSol > 0 && /Aguardando/.test(await p.evaluate(() => document.querySelector("main").innerText)), p.url());

  console.log("\n2. a matriz monta a remessa");
  await loja(1, "/estoque/solicitacoes");
  await p.waitForSelector(`[data-solicitacao="${idSol}"]`, { timeout: 30000 }).catch(() => {});
  checar("na lista da matriz, marcada 'a atender'",
    /a atender/.test(await p.$eval(`[data-solicitacao="${idSol}"]`, (e) => e.innerText).catch(() => "")));
  await p.goto(`${WEB}/estoque/solicitacoes/${idSol}`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#sol-montar", { timeout: 30000 });
  const linha = (idp) => p.$eval(`[data-montar="${idp}"]`, (l) => ({ linha: l.dataset.linha,
    origem: l.querySelector("select")?.value ?? null, qtd: l.querySelector("input")?.value ?? null }));
  const lf = await linha(farinha);
  const la = await linha(acucar);
  checar("farinha (um local) já vem com a origem e a quantidade pedida; açúcar (dois) pergunta",
    lf.origem === String(camara) && lf.qtd === "5" && la.origem === "" && la.qtd === "8", [lf, la]);
  await p.select(`[data-montar-origem="${la.linha}"]`, String(camara));
  await p.click(`[data-montar-qtd="${la.linha}"]`, { clickCount: 3 });
  await p.keyboard.press("Backspace");
  await p.type(`[data-montar-qtd="${la.linha}"]`, "4");
  await p.$eval(`[data-montar="${acucar}"] [data-outro-local]`, (b) => { b.scrollIntoView({ block: "center" }); b.click(); });
  await p.waitForFunction((a) => document.querySelectorAll(`[data-montar="${a}"]`).length === 2, { timeout: 5000 }, acucar).catch(() => {});
  const segunda = await p.$$eval(`[data-montar="${acucar}"]`, (ls) => ({ linha: ls[1]?.dataset.linha, origem: ls[1]?.querySelector("select")?.value }));
  checar("'+ tirar também de outro local' abre a linha já no seco", segunda.origem === String(seco), segunda);
  await p.type(`[data-montar-qtd="${segunda.linha}"]`, "3");
  const lo = await linha(ovos);
  await p.$eval(`[data-nao-vai="${lo.linha}"]`, (b) => { b.scrollIntoView({ block: "center" }); b.click(); });
  // O sal não foi pedido: vai junto.
  await p.type('input[aria-label="Buscar produto"]', `Sal pede ${MARCA}`);
  await p.keyboard.press("Tab");
  await p.waitForSelector(`[data-montar="${sal}"]`, { timeout: 15000 }).catch(() => {});
  const ls = await linha(sal);
  await p.type(`[data-montar-qtd="${ls.linha}"]`, "2");
  await esperar(300);
  const pend = await p.$eval("#sol-pendentes", (e) => e.textContent);
  checar("diz o que fica pendente (açúcar 1 e ovos)", /2 itens ficam pendentes/.test(pend), pend);
  const enviar = await p.$eval("#sol-atender", (b) => b.textContent.trim());
  checar("o botão conta as linhas que vão", enviar === "Enviar remessa com 4 itens", enviar);
  if (FOTOS) await p.screenshot({ path: path.join(FOTOS, "solicitacao-montar.png"), fullPage: true });
  await p.$eval("#sol-atender", (b) => { b.scrollIntoView({ block: "center" }); b.click(); });
  await p.waitForSelector("#sol-resumo-remessa", { timeout: 5000 });
  await clicarTexto("button", /^Enviar$/);
  await p.waitForSelector("#sol-remessa", { timeout: 15000 }).catch(() => {});
  const idRem = Number((await p.$eval("#sol-remessa", (a) => a.getAttribute("href")).catch(() => "")).split("/").pop());
  const idPend = Number((await p.$eval("#sol-pendencias", (a) => a.getAttribute("href")).catch(() => "")).split("/").pop());
  checar("atendida: com o link da remessa e o das pendências", idRem > 0 && idPend > 0, [idRem, idPend]);

  console.log("\n3. as pendências e a remessa");
  const { dados: pendencias } = await api("GET", `/solicitacoes/${idPend}`, undefined, token, F);
  const faltam = Object.fromEntries((pendencias.itens ?? []).map((i) => [i.id_produto, i.quantidade]));
  checar("as pendências: açúcar 1 e ovos 12, abertas",
    pendencias.status === "ABERTA" && faltam[acucar] === 1 && faltam[ovos] === 12 && Object.keys(faltam).length === 2, faltam);
  await p.goto(`${WEB}/transferencias/${idRem}`, { waitUntil: "networkidle2" });
  await p.waitForSelector("table.tabela", { timeout: 30000 }).catch(() => {});
  const texto = (await p.evaluate(() => document.querySelector("main").innerText)).toUpperCase();
  checar("a remessa mostra de que local sai cada item e a solicitação de onde veio",
    texto.includes(`SAI DE CAMARA PEDE ${MARCA}`) && texto.includes(`SAI DE SECO PEDE ${MARCA}`) && texto.includes(`SOLICITAÇÃO #${idSol}`),
    texto.slice(0, 400));
  if (FOTOS) await p.screenshot({ path: path.join(FOTOS, "solicitacao-remessa.png"), fullPage: true });
  checar("o estoque ainda não andou (anda no recebimento)", saldo(acucar, camara) === "4.0" && saldo(acucar, seco) === "6.0");

  console.log("\n4. no celular");
  await p.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
  await loja(1, `/estoque/solicitacoes/${idPend}`);
  await p.waitForSelector("#sol-montar", { timeout: 30000 }).catch(() => {});
  checar("montar não rola para o lado", await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
  if (FOTOS) await p.screenshot({ path: path.join(FOTOS, "solicitacao-celular.png"), fullPage: true });
  checar("nenhum erro de JavaScript", !erros.length, erros);

  // 🔑 10/12/2026, pedido do dono: o programador (o admin local é) exclui a remessa e a solicitação de teste.
  console.log("\n5. excluir (programador)");
  await p.setViewport({ width: 1366, height: 1000 });
  await loja(1, `/transferencias/${idRem}`);
  await p.waitForSelector("#remessa-excluir", { timeout: 30000 }).catch(() => {});
  checar("a remessa mostra o Excluir para o programador", !!(await p.$("#remessa-excluir")));
  await p.$eval("#remessa-excluir", (b) => { b.scrollIntoView({ block: "center" }); b.click(); }).catch(() => {});
  await p.waitForSelector("[role=dialog]", { timeout: 10000 }).catch(() => {});
  await clicarTexto("[role=dialog] button", /^Excluir a remessa$/);
  await p.waitForFunction(() => location.pathname === "/transferencias", { timeout: 20000 }).catch(() => {});
  const { status: stRem } = await api("GET", `/transferencias/${idRem}`, undefined, token, 1);
  checar("excluir leva à lista e a remessa deixa de existir", stRem === 404, stRem);
  await loja(1, `/estoque/solicitacoes/${idSol}`);
  await p.waitForSelector("#sol-excluir", { timeout: 30000 }).catch(() => {});
  checar("a solicitação mostra o Excluir", !!(await p.$("#sol-excluir")));
  await p.$eval("#sol-excluir", (b) => { b.scrollIntoView({ block: "center" }); b.click(); }).catch(() => {});
  await p.waitForSelector("[role=dialog]", { timeout: 10000 }).catch(() => {});
  await clicarTexto("[role=dialog] button", /^Excluir a solicitação$/);
  await p.waitForFunction(() => location.pathname === "/estoque/solicitacoes", { timeout: 20000 }).catch(() => {});
  const { status: stSol } = await api("GET", `/solicitacoes/${idSol}`, undefined, token, F);
  checar("e a solicitação também", stSol === 404, stSol);
} finally {
  await navegador.close();
  // As abertas que sobrarem são canceladas; a remessa em trânsito também (nada foi lançado).
  const { dados: abertas } = await api("GET", "/solicitacoes?status=ABERTA&limite=200", undefined, token, F);
  for (const s of abertas ?? []) if (s.id_unidade_solicitante === F) await api("POST", `/solicitacoes/${s.id}/cancelar`, {}, token, F);
  const { dados: rems } = await api("GET", "/transferencias?status=EM_TRANSITO&limite=200", undefined, token, 1);
  for (const r of rems?.itens ?? rems ?? []) if (r.id_unidade_destino === F) await api("POST", `/transferencias/${r.id}/cancelar`, {}, token, 1);
  sql("    ids = [int(x) for x in sys.argv[1:]]\n    cur.execute('UPDATE locais_estoque SET ativo = false WHERE id = ANY(%s)', (ids,))", camara, seco);
  for (const id of [farinha, acucar, ovos, sal]) await api("DELETE", `/produtos/${id}`, undefined, token);
  await api("PUT", `/unidades/${F}`, { ativo: false }, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
