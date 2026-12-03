/**
 * Estoque ▸ Transferências (02 e 03/12/2026): a nova, em lote (vários produtos, um destino, de verdade: o saldo
 * anda), e a lista, onde ela aparece em cima com os produtos.
 * O que a tela ENVIA está em `verificar-operacional.mjs` (seção 1); a regra do envio, em `smoke_tarefas.py`.
 *
 *    node scripts/verificar-transferencia-lote.mjs     (API na 9200 e o Next na 3100 de pé)
 *    FOTOS=<pasta> guarda as telas.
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
const saldo = (p, l) => sql("    cur.execute('SELECT quantidade FROM estoque_saldos WHERE id_produto = %s AND id_local = %s', (int(sys.argv[1]), int(sys.argv[2]))); r = cur.fetchone(); print(float(r['quantidade']) if r else 0.0)", p, l);

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const local = async (nome) => (await api("POST", "/locais", { nome: `${nome} ${MARCA}`, tipo: "SECO" }, token)).dados.id;
const camara = await local("Camara lote");
const seco = await local("Seco lote");
const cozinha = await local("Cozinha lote");
const novos = [camara, seco, cozinha];
const produto = async (nome) => (await api("POST", "/produtos", { nome: `${nome} lote ${MARCA}`, tipo: "INSUMO", um_estoque: "KG", status: "ATIVO" }, token)).dados.id;
const farinha = await produto("Farinha");
const acucar = await produto("Acucar");
const ovos = await produto("Ovos");
for (const [p, l, q] of [[farinha, camara, 10], [acucar, camara, 4], [acucar, seco, 6], [ovos, seco, 30]]) {
  await api("POST", "/estoque/entradas", { id_produto: p, quantidade: q, custo_unitario: 2, id_local: l }, token);
}

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1366, height: 950 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login");
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);
  // 🔑 Pelo menu: Estoque ▸ Transferências, e o botão "Nova transferência".
  await p.goto(`${WEB}/estoque/transferencias`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#nova-transferencia", { timeout: 30000 });
  checar("o menu tem Estoque ▸ Transferências",
    await p.evaluate(() => !![...document.querySelectorAll('a[href="/estoque/transferencias"]')].length));
  await p.click("#nova-transferencia");
  await p.waitForSelector("#transf-destino", { timeout: 30000 });
  await p.select("#transf-destino", String(cozinha));
  const incluir = async (nome) => {
    const campo = 'input[aria-label="Buscar produto"]';
    await p.waitForSelector(campo);
    await p.type(campo, `${nome} lote ${MARCA}`);
    await p.keyboard.press("Tab");
  };
  console.log("1. três produtos para a cozinha");
  await incluir("Farinha");
  await p.waitForSelector(`[data-origem="${farinha}"]`, { timeout: 15000 });
  await incluir("Acucar");
  await p.waitForSelector(`[data-origem="${acucar}"]`, { timeout: 15000 });
  await incluir("Ovos");
  await p.waitForSelector(`[data-origem="${ovos}"]`, { timeout: 15000 });
  checar("a busca recomeça vazia depois de cada produto",
    await p.$eval('input[aria-label="Buscar produto"]', (i) => i.value) === "");
  checar("farinha e ovos (um local cada) já vêm com a origem; o açúcar (dois) pergunta",
    await p.$eval(`[data-origem="${farinha}"]`, (s) => s.value) === String(camara)
    && await p.$eval(`[data-origem="${ovos}"]`, (s) => s.value) === String(seco)
    && await p.$eval(`[data-origem="${acucar}"]`, (s) => s.value) === "");
  await p.select(`[data-origem="${acucar}"]`, String(seco));
  await p.type(`[data-qtd="${farinha}"]`, "2,5");
  // ⚠️ A barra do topo é fixa: o botão vai ao meio da tela antes do clique.
  await p.waitForSelector(`[data-tudo="${acucar}"]`, { timeout: 5000 });
  await p.$eval(`[data-tudo="${acucar}"]`, (b) => b.scrollIntoView({ block: "center" }));
  await p.click(`[data-tudo="${acucar}"]`);
  await p.type(`[data-qtd="${ovos}"]`, "12");
  checar("'tudo' põe o que tem no local escolhido (6)", await p.$eval(`[data-qtd="${acucar}"]`, (i) => i.value) === "6");

  // 🔑 (02/12/2026) O mesmo produto de dois locais: o açúcar também sai da câmara.
  await p.$eval(`[data-item="${acucar}"] [data-outro-local]`, (b) => { b.scrollIntoView({ block: "center" }); b.click(); });
  await p.waitForFunction((id) => document.querySelectorAll(`[data-item="${id}"]`).length === 2, { timeout: 5000 }, acucar).catch(() => {});
  const linhasAcucar = await p.$$eval(`[data-item="${acucar}"]`, (ls) => ls.map((l) => ({
    linha: l.dataset.linha, origem: l.querySelector("select").value,
    opcoes: [...l.querySelectorAll("select option")].map((o) => o.value).filter(Boolean) })));
  checar("'tirar também de outro local' abre a segunda linha já na câmara (o único local que sobrou)",
    linhasAcucar.length === 2 && linhasAcucar[1].origem === String(camara)
    && !linhasAcucar[1].opcoes.includes(String(seco)) && !linhasAcucar[0].opcoes.includes(String(camara)), linhasAcucar);
  await p.type(`[data-linha="${linhasAcucar[1].linha}"] [data-qtd]`, "3");
  checar("sem local sobrando, o botão some", !(await p.$(`[data-item="${acucar}"] [data-outro-local]`)));
  await incluir("Acucar");
  await esperar(1500);
  checar("buscar de novo, com os dois locais em uso, não cria terceira linha",
    (await p.$$(`[data-item="${acucar}"]`)).length === 2);
  if (FOTOS) await p.screenshot({ path: path.join(FOTOS, "transferencia-lote.png"), fullPage: true });
  await p.$eval("#transf-enviar", (b) => b.scrollIntoView({ block: "center" }));
  await p.click("#transf-enviar");
  await p.waitForSelector("#transf-resumo", { timeout: 5000 });
  if (FOTOS) await p.screenshot({ path: path.join(FOTOS, "transferencia-lote-confirmar.png") });
  await p.evaluate(() => [...document.querySelectorAll("button")]
    .filter((b) => b.textContent.trim() === "Transferir 4 itens").pop()?.click());
  // Feita, volta para a lista.
  await p.waitForSelector("#lista-transferencias", { timeout: 20000 }).catch(() => {});
  await esperar(500);
  checar("o saldo andou: cozinha com 2,5 de farinha, 9 de açúcar (6 + 3) e 12 ovos",
    saldo(farinha, cozinha) === "2.5" && saldo(acucar, cozinha) === "9.0" && saldo(ovos, cozinha) === "12.0",
    [saldo(farinha, cozinha), saldo(acucar, cozinha), saldo(ovos, cozinha)]);
  checar("e saiu de onde a tela dizia (câmara 7,5 de farinha e 1 de açúcar; seco 0 de açúcar e 18 ovos)",
    saldo(farinha, camara) === "7.5" && saldo(acucar, seco) === "0.0" && saldo(ovos, seco) === "18.0"
    && saldo(acucar, camara) === "1.0", [saldo(farinha, camara), saldo(acucar, seco), saldo(ovos, seco), saldo(acucar, camara)]);
  const topo = await p.evaluate(() => {
    const l = document.querySelector("#lista-transferencias tbody tr[data-transferencia]");
    return l ? { id: l.dataset.transferencia, texto: l.innerText } : null;
  });
  checar("volta para a lista, com ela em cima: a cozinha e 4 itens",
    p.url().endsWith("/estoque/transferencias") && !!topo && topo.texto.toUpperCase().includes(`COZINHA LOTE ${MARCA}`) && topo.texto.split(String.fromCharCode(9)).map((x) => x.trim()).includes("4"),
    [p.url(), topo]);
  await p.click(`#lista-transferencias tr[data-transferencia="${topo?.id}"]`);
  await p.waitForSelector(`[data-itens-transferencia="${topo?.id}"]`, { timeout: 5000 }).catch(() => {});
  // ⚠️ O cadastro grava os nomes em maiúsculas.
  const abertos = (await p.$eval(`[data-itens-transferencia="${topo?.id}"]`, (e) => e.innerText).catch(() => "")).toUpperCase();
  checar("clicar abre os produtos, cada um com de onde saiu",
    abertos.includes(`SAIU DE SECO LOTE ${MARCA}`) && abertos.includes(`SAIU DE CAMARA LOTE ${MARCA}`)
    && (abertos.match(/ACUCAR LOTE/g) ?? []).length === 2, abertos);
  if (FOTOS) await p.screenshot({ path: path.join(FOTOS, "transferencias-lista.png"), fullPage: true });

  // 🔑 (03/12/2026, dono: "na busca de produto pode colocar uma multisseleção") A lupa marca vários de uma vez.
  console.log("\n1b. vários produtos de uma vez, pela lupa");
  await p.goto(`${WEB}/estoque/transferencias/nova`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#transf-destino", { timeout: 30000 });
  await p.select("#transf-destino", String(cozinha));
  await incluir("Farinha");
  await p.waitForSelector(`[data-origem="${farinha}"]`, { timeout: 15000 });
  await p.click('button[aria-label="Buscar produto"]');
  await p.waitForSelector('[role="dialog"] input.campo', { timeout: 10000 });
  await p.type('[role="dialog"] input.campo', `lote ${MARCA}`);
  await p.waitForFunction((m) => [...document.querySelectorAll('[role="dialog"] label')]
    .filter((l) => l.textContent.toUpperCase().includes(m)).length === 3, { timeout: 15000 }, `LOTE ${MARCA}`).catch(() => {});
  const janela = await p.$$eval('[role="dialog"] label', (ls) => ls.map((l) => ({
    nome: l.textContent.toUpperCase(), travado: l.querySelector("input").disabled, marcado: l.querySelector("input").checked })));
  const daFarinha = janela.find((l) => l.nome.includes("FARINHA"));
  checar("a janela tem caixinhas, e o que já está na lista vem marcado e travado",
    janela.length === 3 && !!daFarinha?.travado && daFarinha?.marcado && /JÁ NA LISTA/.test(daFarinha?.nome ?? ""), janela);
  await p.evaluate(() => [...document.querySelectorAll('[role="dialog"] label')]
    .filter((l) => !l.querySelector("input").disabled).forEach((l) => l.querySelector("input").click()));
  const botaoJanela = await p.evaluate(() => [...document.querySelectorAll('[role="dialog"] button')]
    .find((b) => /^Acrescentar/.test(b.textContent.trim()))?.textContent.trim());
  checar("marcar os outros dois: 'Acrescentar 2'", botaoJanela === "Acrescentar 2", botaoJanela);
  await p.evaluate(() => [...document.querySelectorAll('[role="dialog"] button')]
    .find((b) => /^Acrescentar/.test(b.textContent.trim()))?.click());
  await p.waitForFunction((a, o) => !!document.querySelector(`[data-item="${a}"]`) && !!document.querySelector(`[data-item="${o}"]`),
    { timeout: 15000 }, acucar, ovos).catch(() => {});
  const linhas = await p.$$eval("#transf-itens [data-item]", (ls) => ls.map((l) => Number(l.dataset.item)));
  checar("viram uma linha cada, e a farinha não se repete",
    linhas.length === 3 && linhas.filter((x) => x === farinha).length === 1 && linhas.includes(acucar) && linhas.includes(ovos), linhas);
  checar("cada uma já com os locais onde tem saldo (ovos: só o seco, já escolhido)",
    await p.$eval(`[data-origem="${ovos}"]`, (s) => s.value).catch(() => "") === String(seco));
  if (FOTOS) await p.screenshot({ path: path.join(FOTOS, "transferencia-varios.png"), fullPage: true });

  console.log("\n2. no celular");
  // ⚠️ Trocar para o modo celular recarrega a página: abre de novo e escolhe o tipo.
  await p.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
  await p.goto(`${WEB}/estoque/transferencias`, { waitUntil: "networkidle2" });
  await p.waitForSelector("[data-cartao-transferencia]", { timeout: 30000 }).catch(() => {});
  checar("a lista vira cartões e não rola para o lado",
    !!(await p.$("[data-cartao-transferencia]")) && await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
  if (FOTOS) await p.screenshot({ path: path.join(FOTOS, "transferencias-lista-celular.png"), fullPage: true });
  await p.goto(`${WEB}/estoque/transferencias/nova`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#transf-destino", { timeout: 30000 });
  await p.select("#transf-destino", String(cozinha));
  await incluir("Farinha");
  await p.waitForSelector(`[data-origem="${farinha}"]`, { timeout: 15000 });
  checar("a nova não rola para o lado", await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
  if (FOTOS) await p.screenshot({ path: path.join(FOTOS, "transferencia-lote-celular.png"), fullPage: true });
  checar("nenhum erro de JavaScript", !erros.length, erros);
} finally {
  await navegador.close();
  sql("    ids = [int(x) for x in sys.argv[1:]]\n    cur.execute('UPDATE locais_estoque SET ativo = false WHERE id = ANY(%s)', (ids,))", ...novos);
  for (const id of [farinha, acucar, ovos]) await api("DELETE", `/produtos/${id}`, undefined, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
