/**
 * Pedidos do dono de 05/12/2026 no cadastro do catálogo (188), no navegador. A regra está em
 * `api/tests/smoke_cesta_e_pix.py`; aqui, as TELAS:
 *  - o voltar para os catálogos à ESQUERDA (era um botão à direita);
 *  - o item abre numa JANELA no meio, larga (era a gaveta lateral);
 *  - itens para montar: mínimo/máximo largos, o produto inativo marcado (e sai ao gravar), item por descrição e a
 *    lista "só da casa";
 *  - a aba Pedidos com o Pix pelo app (retirada e/ou entrega);
 *  - o site: o Pix só no modo ligado e a tela do Pix do pedido.
 * O cenário é montado pela API e sai no fim (o catálogo é inativado; os produtos de teste, inativados).
 *
 *    node scripts/verificar-catalogo-cadastro.mjs     (API na 9200 e o Next na 3100 de pé)
 */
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
  return { status: r.status, dados: texto ? JSON.parse(texto) : null };
}

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const produtos = [];
async function produto(nome, preco) {
  const { dados: p } = await api("POST", "/produtos", { nome: `${nome} ${MARCA}`, tipo: "INSUMO", um_estoque: "UN", controla_estoque: false }, token);
  const { dados: atual } = await api("GET", `/produtos/${p.id}`, undefined, token);
  await api("PUT", `/produtos/${p.id}`, { ...atual, integrado_pdv: true, preco_venda: preco }, token);
  produtos.push(p.id);
  return p.id;
}

console.log("0. cenário: Cesta A e B; na A, Geleia e o Mel (que vai ser inativado)");
const A = await produto("CC CESTA A", 30), B = await produto("CC CESTA B", 40);
const GELEIA = await produto("CC GELEIA", 12), MEL = await produto("CC MEL", 9);
await api("PUT", `/produtos/${A}/adicionais`, [{ nome: "Itens da cesta", minimo: 1, maximo: 12, opcoes: [
  { nome: "Geleia", id_produto_ref: GELEIA }, { nome: "Mel", id_produto_ref: MEL }] }], token);
const { dados: mel } = await api("GET", `/produtos/${MEL}`, undefined, token);
await api("PUT", `/produtos/${MEL}`, { ...mel, ativo: false }, token);
const { dados: cat } = await api("POST", "/catalogos", { nome: `Cadastro ${MARCA}`, origem: "PRODUTOS", situacao: "ATIVO" }, token);
const { dados: g } = await api("POST", `/catalogos/${cat.id}/categorias`, { nome: "Presentes" }, token);
await api("POST", `/catalogos/categorias/${g.id}/escolhas`, { nome: "Monte sua cesta",
  opcoes: [{ id_produto: A, rotulo: "Cesta A" }, { id_produto: B, rotulo: "Cesta B" }] }, token);
await api("PUT", `/pedidos/config/${cat.id}`, { aceita: true, retirada: true, entrega: true, taxa_entrega: 0, pedido_minimo: 0,
  antecedencia_min: 30, antecedencia_max_dias: 7, pagamentos: ["RETIRADA"], texto_pagamento: null, pix_modos: [] }, token);

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1366, height: 950 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login", { timeout: 120000 });
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  console.log("\n1. o voltar à esquerda");
  await p.goto(`${WEB}/catalogos/${cat.id}?aba=cardapio`, { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector("#catalogo-voltar", { timeout: 30000 }).catch(() => {});
  const pos = await p.evaluate(() => {
    const v = document.querySelector("#catalogo-voltar")?.getBoundingClientRect();
    const h = document.querySelector("h1")?.getBoundingClientRect();
    return v && h ? { v: v.left, vt: v.top, h: h.left, ht: h.top } : null;
  });
  checar("o '← Catálogos' fica à esquerda, acima do título", pos && pos.v <= pos.h + 2 && pos.vt < pos.ht, pos);
  checar("e não há mais o botão '← catálogos' à direita",
    await p.evaluate(() => ![...document.querySelectorAll("header a.btn")].some((a) => /catálogos/i.test(a.textContent))));

  console.log("\n2. o item abre numa janela no meio");
  await p.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.getAttribute("aria-label") === "abrir Monte sua cesta")?.click());
  await p.waitForSelector("#janela-do-prato", { timeout: 10000 }).catch(() => {});
  const janela = await p.evaluate(() => {
    const d = document.querySelector("#janela-do-prato")?.closest('[role="dialog"]');
    return d && { tag: d.tagName, largura: d.getBoundingClientRect().width };
  });
  checar("é uma janela (não a gaveta lateral) e larga (> 1000px numa tela de 1366)",
    janela && janela.tag !== "ASIDE" && janela.largura > 1000, janela);

  console.log("\n3. itens para montar");
  await p.evaluate(() => [...document.querySelectorAll("#itens-para-montar summary")].find((s) => s.textContent.includes("Cesta A"))?.click());
  await p.waitForSelector(`[data-montar="${A}"] input[aria-label="máximo"]`, { timeout: 8000 }).catch(() => {});
  const largura = await p.$eval(`[data-montar="${A}"] input[aria-label="máximo"]`, (e) => e.getBoundingClientRect().width).catch(() => 0);
  checar("o máximo tem espaço para dois dígitos (≥ 70px)", largura >= 70, largura);
  checar("o Mel aparece como produto inativo", await p.$eval(`[data-montar="${A}"] [data-produto-inativo]`,
    (e) => /inativo/.test(e.textContent)).catch(() => false));
  await p.$eval(`[data-montar="${A}"] [data-mais-descricao="0"]`, (b) => b.click());
  await p.waitForSelector(`[data-montar="${A}"] [data-item-descricao]`, { timeout: 5000 }).catch(() => {});
  await p.type(`[data-montar="${A}"] [data-item-descricao]`, "Vermelho");
  await p.$eval(`[data-montar="${A}"] [data-novo-interno]`, (b) => b.click());
  await p.waitForSelector(`[data-montar="${A}"] [data-grupo-montar="1"]`, { timeout: 5000 }).catch(() => {});
  checar("o grupo 'só da casa' nasce marcado e sem mínimo/máximo",
    await p.$eval(`[data-montar="${A}"] [data-grupo-montar="1"]`, (d) => d.querySelector("[data-grupo-interno]")?.checked
      && !d.querySelector('input[aria-label="máximo"]')).catch(() => false));
  // ⚠️ (08/12) Esperar o botão do grupo novo ANTES de clicar e o campo dele aparecer: com a máquina lenta
  // o clique saía antes de o grupo existir, e `campos[1]` era undefined — a suíte estourava sem dizer nada.
  await p.waitForSelector(`[data-montar="${A}"] [data-mais-descricao="1"]`, { timeout: 15000 }).catch(() => {});
  await p.$eval(`[data-montar="${A}"] [data-mais-descricao="1"]`, (b) => b.click()).catch(() => {});
  await p.waitForFunction((id) => document.querySelectorAll(`[data-montar="${id}"] [data-item-descricao]`).length === 2,
    { timeout: 15000 }, A).catch(() => {});
  const campos = await p.$$(`[data-montar="${A}"] [data-item-descricao]`);
  checar("o grupo só da casa ganha o campo do item", campos.length === 2, campos.length);
  if (campos[1]) await campos[1].type("Palha");
  const resposta = p.waitForResponse((r) => r.url().endsWith(`/produtos/${A}/adicionais`) && r.request().method() === "PUT");
  await p.evaluate((id) => [...document.querySelectorAll(`[data-montar="${id}"] button`)]
    .find((b) => b.textContent.startsWith("Gravar itens"))?.click(), A);
  const r = await resposta;
  const corpo = await r.json().catch(() => ({}));
  checar("gravar passa e diz que o Mel saiu", r.status() === 200 && (corpo.removidos || []).includes("Mel"), corpo);
  const { dados: depois } = await api("GET", `/produtos/${A}/cardapio`, undefined, token);
  const [g1, g2] = depois.adicionais;
  checar("na base: a Geleia e o Vermelho (por descrição), sem o Mel",
    g1?.opcoes.map((o) => o.nome).join() === "Geleia,Vermelho", g1);
  checar("e o grupo só da casa com a Palha", g2?.interno === true && g2.opcoes[0]?.nome === "Palha", g2);
  await p.keyboard.press("Escape");
  await esperar(300);

  console.log("\n4. a aba Pedidos: o Pix pelo app");
  await p.goto(`${WEB}/catalogos/${cat.id}?aba=pedidos`, { waitUntil: "networkidle2" });
  await p.waitForFunction(() => document.body.innerText.includes("Pix pelo app"), { timeout: 15000 }).catch(() => {});
  await p.evaluate(() => [...document.querySelectorAll("label")].find((l) => l.textContent.startsWith("Pix pelo app"))
    ?.querySelector("input")?.click());
  await p.waitForSelector("#pedidos-pix", { timeout: 5000 }).catch(() => {});
  checar("marcar o Pix mostra 'na retirada' e 'na entrega'",
    await p.$$eval("#pedidos-pix [data-pix-modo]", (l) => l.map((x) => x.dataset.pixModo).join()).catch(() => "") === "RETIRADA,ENTREGA");
  await p.$eval('#pedidos-pix [data-pix-modo="RETIRADA"]', (c) => c.click());
  const salvou = p.waitForResponse((x) => x.url().includes(`/pedidos/config/${cat.id}`) && x.request().method() === "PUT");
  await p.evaluate(() => [...document.querySelectorAll("button")].find((b) => b.textContent === "Salvar pedidos")?.click());
  checar("salvar grava o Pix na retirada", await salvou.then(async (x) => x.status() === 200
    && JSON.stringify((await x.json()).pix_modos) === '["RETIRADA"]').catch(() => false));

  console.log("\n5. o site: o Pix só no modo ligado, e a tela do Pix do pedido");
  const s = await navegador.newPage();
  s.on("pageerror", (e) => erros.push(String(e)));
  await s.setViewport({ width: 390, height: 844 });
  await s.goto(`${WEB}/portal/?loja=1`, { waitUntil: "networkidle2" });
  const modos = await s.evaluate(() => {
    cardapio = { pedidos: { pagamentos: [{ valor: "RETIRADA", rotulo: "Na retirada" },
                                         { valor: "PIX", rotulo: "Pix pelo app", modos: ["RETIRADA"] }] } };
    pedidoModo = "ENTREGA";
    const naEntrega = pagamentosDoModo().map((x) => x.valor).join();
    pedidoModo = "RETIRADA";
    return { naEntrega, naRetirada: pagamentosDoModo().map((x) => x.valor).join() };
  });
  checar("na entrega (sem Pix) só 'Na retirada'; na retirada, o Pix também",
    modos.naEntrega === "RETIRADA" && modos.naRetirada === "RETIRADA,PIX", modos);
  await s.evaluate(() => mostrarPixDoPedido({ numero: 42, total: 53, situacao: "NOVO", token: "tok-teste",
    comprovante_enviado: false, pix: { copia_e_cola: "000201PIXTESTE", chave: "pix@casa.com", tipo: "E-mail",
                                       recebedor: "BOTANE", referencia: "PEDIDO9" } }, true));
  const tela = await s.evaluate(() => ({
    ativa: !!document.querySelector('[data-tela="pedido-pix"][data-ativa]'),
    qr: document.querySelector("#pedido-qr").getAttribute("src"),
    copia: document.querySelector("#pedido-copia").value,
    botao: document.querySelector("#pedido-enviar-comprovante").textContent,
    recibo: document.querySelector("#recibo-pedido-pix").textContent,
  }));
  checar("a tela do Pix: QR pelo token, copia e cola, valor e 'Enviar o comprovante'",
    tela.ativa && tela.qr.endsWith("/pedidos/pix/tok-teste/pix.png") && tela.copia === "000201PIXTESTE"
    && /Enviar o comprovante/.test(tela.botao) && /53,00/.test(tela.recibo) && /PEDIDO9/.test(tela.recibo), tela);
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
  await api("PUT", `/catalogos/${cat.id}`, { situacao: "INATIVO" }, token);
  for (const id of produtos) {
    const { dados: x } = await api("GET", `/produtos/${id}`, undefined, token);
    if (x?.ativo) await api("PUT", `/produtos/${id}`, { ...x, ativo: false }, token);
  }
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
