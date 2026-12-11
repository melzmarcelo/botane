/**
 * Notificações da loja na aba WhatsApp (184, 04/12/2026). A regra está em `smoke_notificacoes_loja.py`; aqui, a TELA.
 *
 *    node scripts/verificar-notificacoes-loja.mjs     (API na 9200 e o Next na 3100 de pé)
 *
 * ⚠️ A configuração da loja 1 volta a ser a de antes no `finally`.
 */
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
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

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const { dados: antes } = await api("GET", "/unidades/1/whatsapp/notificacoes", undefined, token);
await api("PUT", "/unidades/1/whatsapp/notificacoes", { telefones: [], tipos: [], emails: [] }, token);

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1366, height: 950 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login", { timeout: 120000 });
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);
  // 🔑 (09/12/2026) A tela virou Notificações; o endereço antigo leva até ela, com a loja e a aba.
  await p.goto(`${WEB}/whatsapp?loja=1&aba=notificacoes`, { waitUntil: "networkidle2", timeout: 120000 });
  await p.waitForSelector("#notificacoes-loja", { timeout: 30000 });
  checar("o endereço antigo /whatsapp leva a /notificacoes, na mesma aba",
    await p.evaluate(() => location.pathname === "/notificacoes" && /aba=notificacoes/.test(location.search)));
  checar("o título é Notificações, com as abas Envios e Recebidos",
    await p.evaluate(() => [...document.querySelectorAll("h1")].some((h) => h.textContent.trim() === "Notificações")
      && !!document.querySelector('[data-aba-whatsapp="envios"]') && !!document.querySelector('[data-aba-whatsapp="recebidos"]')));
  checar("lista os avisos na hora e os da central",
    await p.evaluate(() => !!document.querySelector('[data-notif-tipo="reserva_nova"]') && !!document.querySelector('[data-notif-tipo="gondolas.ruptura"]')));

  await p.type('[data-notif-telefone="0"]', "47999990004");
  await p.type('[data-notif-nome="telefone-0"]', "Ana Gerente");
  await p.click("#notif-mais-telefone");
  await p.type('[data-notif-telefone="1"]', "(47) 99999-0005");
  // ⚠️ Clique pelo elemento: marcar um aviso mostra quem recebe embaixo dele e a lista desce.
  await p.$eval('[data-notif-tipo="remessa_a_caminho"]', (e) => e.click());
  await p.$eval('[data-notif-tipo="compras.ordem_aguardando"]', (e) => e.click());
  // 🔑 207: embaixo do aviso só os NOMES de quem recebe (o número para quem não tem nome) e o botão "quem recebe".
  await p.waitForSelector('[data-notif-destinos="remessa_a_caminho"] [data-notif-recebe="47999990004"]', { timeout: 5000 });
  checar("o aviso marcado mostra quem recebe pelo nome (e o número de quem não tem nome)",
    await p.$$eval('[data-notif-destinos="remessa_a_caminho"] [data-notif-recebe]', (bs) =>
      bs.map((b) => b.textContent).join("|") === "Ana Gerente|(47) 99999-0005"));
  checar("sem caixinhas na tela principal: a escolha é na janela",
    !(await p.$('#notificacoes-loja [data-notif-escolha]')) && !!(await p.$('[data-notif-vincular="remessa_a_caminho"]')));
  // 🔑 187: a remessa só para o segundo telefone — pela janela.
  await p.$eval('[data-notif-vincular="remessa_a_caminho"]', (b) => b.click());
  await p.waitForSelector('[data-notif-janela="remessa_a_caminho"]', { timeout: 5000 });
  checar("a janela lista os contatos com nome e número, todos marcados",
    await p.$$eval('[data-notif-janela="remessa_a_caminho"] [data-notif-escolha]', (cs) => cs.length === 2 && cs.every((c) => c.checked))
    && await p.$eval('[data-notif-janela="remessa_a_caminho"]', (e) => /Ana Gerente/.test(e.innerText) && /\(47\) 99999-0004/.test(e.innerText)));
  await p.$eval('[data-notif-janela="remessa_a_caminho"] [data-notif-escolha="47999990004"]', (c) => c.click());
  await p.click("#notif-quem-pronto");
  await p.waitForFunction(() => !document.querySelector("[data-notif-janela]"), { timeout: 5000 }).catch(() => {});
  checar("fechada a janela, embaixo do aviso fica só quem recebe",
    await p.$$eval('[data-notif-destinos="remessa_a_caminho"] [data-notif-recebe]', (bs) =>
      bs.map((b) => b.getAttribute("data-notif-recebe")).join("|") === "47999990005"));
  // 🔑 201: e-mails, e cada aviso escolhe os seus — a ordem de compra só por e-mail (os dois telefones desmarcados).
  await p.type('[data-notif-campo="email-0"]', "Gerencia@Exemplo.com");
  await p.waitForSelector('[data-notif-destinos="compras.ordem_aguardando"] [data-notif-recebe="gerencia@exemplo.com"]', { timeout: 5000 });
  checar("o e-mail aparece entre quem recebe em cada aviso marcado",
    !!(await p.$('[data-notif-destinos="remessa_a_caminho"] [data-notif-recebe="gerencia@exemplo.com"]')));
  await p.$eval('[data-notif-vincular="compras.ordem_aguardando"]', (b) => b.click());
  await p.waitForSelector('[data-notif-janela="compras.ordem_aguardando"]', { timeout: 5000 });
  await p.click("#notif-quem-nenhum");
  checar("desmarcar todos avisa que ninguém recebe",
    await p.$eval("#notif-quem-recebe", (e) => /Ninguém recebe/.test(e.innerText)));
  await p.$eval('[data-notif-janela="compras.ordem_aguardando"] [data-notif-escolha="gerencia@exemplo.com"]', (c) => c.click());
  await p.click("#notif-quem-pronto");
  await p.$eval('[data-notif-vincular="remessa_a_caminho"]', (b) => b.click());
  await p.waitForSelector('[data-notif-janela="remessa_a_caminho"]', { timeout: 5000 });
  await p.$eval('[data-notif-janela="remessa_a_caminho"] [data-notif-escolha="gerencia@exemplo.com"]', (c) => c.click());
  await p.click("#notif-quem-pronto");
  const resposta = p.waitForResponse((r) => r.url().endsWith("/whatsapp/notificacoes") && r.request().method() === "PUT");
  await p.click("#notif-salvar");
  checar("salvar grava", (await resposta).status() === 200);
  const { dados: depois } = await api("GET", "/unidades/1/whatsapp/notificacoes", undefined, token);
  checar("na base: os dois telefones e os dois avisos",
    JSON.stringify(depois.telefones) === JSON.stringify(["47999990004", "47999990005"])
    && JSON.stringify(depois.tipos) === JSON.stringify(["remessa_a_caminho", "compras.ordem_aguardando"]), depois);
  checar("e a remessa vai só para o segundo telefone; a ordem de compra, só por e-mail",
    JSON.stringify(depois.destinos) === JSON.stringify({ remessa_a_caminho: ["47999990005"], "compras.ordem_aguardando": [] }),
    depois.destinos);
  checar("na base: o e-mail em minúscula, fora da remessa",
    JSON.stringify(depois.emails) === JSON.stringify(["gerencia@exemplo.com"])
    && JSON.stringify(depois.destinos_email) === JSON.stringify({ remessa_a_caminho: [] }), [depois.emails, depois.destinos_email]);
  await p.reload({ waitUntil: "networkidle2" });
  await p.waitForSelector('[data-notif-telefone="1"]', { timeout: 30000 });
  checar("ao voltar, o telefone aparece formatado e o aviso marcado",
    await p.$eval('[data-notif-telefone="0"]', (e) => e.value) === "(47) 99999-0004"
    && await p.$eval('[data-notif-tipo="remessa_a_caminho"]', (e) => e.checked));
  checar("e o e-mail continua lá", await p.$eval('[data-notif-campo="email-0"]', (e) => e.value) === "gerencia@exemplo.com");
  checar("e o nome do contato voltou", await p.$eval('[data-notif-nome="telefone-0"]', (e) => e.value) === "Ana Gerente"
    && JSON.stringify(depois.nomes) === JSON.stringify({ "47999990004": "Ana Gerente" }), depois.nomes);
  // Envios: WhatsApp e e-mail; Recebidos: o que os clientes escreveram.
  await p.click('[data-aba-whatsapp="envios"]');
  await p.waitForFunction(() => /E-mails das notificações/.test(document.body.innerText) && /WhatsApp da loja/.test(document.body.innerText),
    { timeout: 20000 }).catch(() => {});
  checar("Envios mostra o WhatsApp e os e-mails",
    await p.evaluate(() => /E-mails das notificações/.test(document.body.innerText) && /WhatsApp da loja/.test(document.body.innerText)
      && !/Mensagens recebidas/.test(document.body.innerText)));
  await p.click('[data-aba-whatsapp="recebidos"]');
  await p.waitForFunction(() => /Mensagens recebidas/.test(document.body.innerText), { timeout: 20000 }).catch(() => {});
  checar("Recebidos mostra as mensagens recebidas", await p.evaluate(() => /Mensagens recebidas/.test(document.body.innerText)));
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
  await api("PUT", "/unidades/1/whatsapp/notificacoes", {
    telefones: antes?.telefones ?? [], tipos: antes?.tipos ?? [], destinos: antes?.destinos ?? {},
    emails: antes?.emails ?? [], destinos_email: antes?.destinos_email ?? {},
    horarios: antes?.horarios ?? {}, nomes: antes?.nomes ?? {},
  }, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
