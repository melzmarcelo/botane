/**
 * De quem é a tela: a loja, a empresa ou a rede (09/12/2026, pedido do dono). A regra da API está em
 * `api/tests/smoke_lojas_da_consulta.py`; aqui, a TELA: a faixa no topo de cada tela, a etiqueta da loja com a cor
 * dela e o "Ver: esta loja · outra · rede" das Métricas do app.
 *
 *    node scripts/verificar-escopo-lojas.mjs     (API na 9200 e o Next na 3100 de pé)
 *
 * ⚠️ Cria uma filial de teste (a faixa só aparece com mais de uma loja) e a DESATIVA no fim, como as outras suítes.
 */
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
const PREFIXO = "Filial escopo";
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
const marca = Math.random().toString(36).slice(2, 8);

async function desativar() {
  const { dados: lista } = await api("GET", "/unidades?incluir_inativas=true", undefined, token);
  for (const u of lista ?? []) {
    if (u.ativo && String(u.nome).startsWith(PREFIXO)) await api("PUT", `/unidades/${u.id}`, { ativo: false }, token);
  }
}

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1366, height: 950 } });
try {
  const { status, dados: filial } = await api("POST", "/unidades", { nome: `${PREFIXO} ${marca}`, apelido: `E${marca}` }, token);
  checar("uma filial de teste para haver duas lojas", status === 201, filial);
  const FILIAL = filial.id;
  // O login de novo: as lojas que a pessoa enxerga vêm no /eu, e a filial acabou de nascer.
  const { dados: login2 } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });

  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login", { timeout: 120000 });
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login2.access_token, login2.refresh_token);

  const faixa = async (caminho) => {
    await p.goto(WEB + caminho, { waitUntil: "networkidle2", timeout: 120000 });
    await p.waitForSelector(".faixa-escopo", { timeout: 30000 }).catch(() => {});
    return p.evaluate(() => {
      const f = document.querySelector(".faixa-escopo");
      return f ? { escopo: f.dataset.escopo, loja: f.dataset.escopoLoja ?? null, texto: f.textContent } : null;
    });
  };

  console.log("\n1. a faixa diz de quem é a tela");
  let f = await faixa("/estoque");
  checar("Saldos: a loja do seletor, só desta loja", f?.escopo === "loja" && f.loja === "1" && /só desta loja/.test(f.texto), f);
  checar("a etiqueta do topo diz 'Loja' e leva a cor da loja",
    await p.evaluate(() => { const s = document.querySelector("#seletor-loja"); return !!s && s.style.borderColor !== "" && /Loja/.test(s.closest("label")?.textContent ?? ""); }));
  f = await faixa("/produtos");
  checar("Produtos: cadastro da empresa", f?.escopo === "empresa" && /todas as lojas/.test(f.texto), f);
  f = await faixa("/fichas");
  checar("Fichas: cadastro da empresa, com o custo pela loja", f?.escopo === "empresa" && /custo/.test(f.texto), f);
  f = await faixa("/rede");
  checar("Rede: todas as lojas", f?.escopo === "rede", f);
  f = await faixa("/auditoria");
  checar("Auditoria: todas as lojas (ela não filtra por loja)", f?.escopo === "rede", f);
  f = await faixa("/reservas/clientes");
  checar("Clientes: a base única da rede", f?.escopo === "rede" && /base de clientes/.test(f.texto), f);
  await p.goto(WEB + "/perfil", { waitUntil: "networkidle2", timeout: 120000 });
  checar("Perfil (pessoal): sem faixa", !(await p.$(".faixa-escopo")));

  console.log("\n2. Métricas do app: ver outra loja ou a rede sem trocar o seletor");
  f = await faixa("/reservas/app/metricas");
  checar("abre na loja do seletor, dizendo que dá para escolher", f?.escopo === "escolha" && f.loja === "1", f);
  checar("o 'Ver' mostra as duas lojas e a rede",
    await p.$$eval("#escolha-lojas [data-escolha-loja]", (bs) => bs.map((b) => b.dataset.escolhaLoja)).then((v) =>
      v.includes("1") && v.includes(String(FILIAL)) && v.includes("todas")));
  let pedido = p.waitForRequest((r) => r.url().includes("/reservas/app/metricas") && r.url().includes("lojas=todas"), { timeout: 20000 });
  await p.click('[data-escolha-loja="todas"]');
  checar("Rede: a consulta vai com lojas=todas", !!(await pedido.catch(() => null)));
  await p.waitForFunction(() => document.querySelector(".faixa-escopo")?.dataset.escopo === "rede", { timeout: 10000 }).catch(() => {});
  checar("e a faixa passa a dizer Rede, lembrando que o seletor não mudou",
    await p.evaluate(() => { const f = document.querySelector(".faixa-escopo"); return f?.dataset.escopo === "rede" && /seletor continua/.test(f.textContent); }));
  checar("a escolha fica no endereço", p.url().includes("lojas=todas"), p.url());
  pedido = p.waitForRequest((r) => r.url().includes(`lojas=${FILIAL}`), { timeout: 20000 });
  await p.click(`[data-escolha-loja="${FILIAL}"]`);
  checar("Outra loja: a consulta vai com o id dela", !!(await pedido.catch(() => null)));
  await p.waitForFunction((id) => document.querySelector(".faixa-escopo")?.dataset.escopoLoja === String(id), { timeout: 10000 }, FILIAL).catch(() => {});
  checar("e a faixa mostra a outra loja", await p.evaluate((id) => document.querySelector(".faixa-escopo")?.dataset.escopoLoja === String(id), FILIAL));
  checar("o seletor do topo continua na loja 1", await p.$eval("#seletor-loja", (s) => s.value) === "1");
  await p.click('[data-escolha-loja="1"]');
  await p.waitForFunction(() => !location.search.includes("lojas="), { timeout: 10000 }).catch(() => {});
  checar("voltar à loja atual tira a escolha do endereço", !p.url().includes("lojas="), p.url());

  console.log("\n3. as telas de prioridade alta: Reservas ▸ Painel, Vales ▸ Emissão, Pedidos e Fidelidade ▸ Painel");
  for (const [caminho, rota] of [["/reservas/painel", "/reservas/painel"], ["/vales/emissao", "/vales/emissoes"],
                                 ["/pedidos?situacao=todos", "/pedidos?"]]) {
    f = await faixa(caminho);
    checar(`${caminho}: abre na loja do seletor, com a escolha`, f?.escopo === "escolha" && f.loja === "1", f);
    await p.waitForSelector('[data-escolha-loja="todas"]', { timeout: 20000 }).catch(() => {});
    pedido = p.waitForRequest((r) => r.url().includes(rota) && r.url().includes("lojas=todas"), { timeout: 20000 });
    await p.click('[data-escolha-loja="todas"]').catch(() => {});
    checar(`${caminho}: a rede vai à API com lojas=todas`, !!(await pedido.catch(() => null)));
  }
  // ⚠️ A base pode não ter pedido em loja ativa: aí a lista vem vazia, sem tabela (a coluna "Loja" da resposta
  // está conferida em smoke_lojas_da_consulta).
  await p.waitForFunction(() => [...document.querySelectorAll("th")].some((t) => t.textContent === "Loja")
    || /Nenhum pedido aqui/.test(document.body.textContent), { timeout: 10000 }).catch(() => {});
  checar("Pedidos na rede: a lista ganha a coluna Loja (ou vem vazia)",
    await p.evaluate(() => [...document.querySelectorAll("th")].some((t) => t.textContent === "Loja")
      || (/Nenhum pedido aqui/.test(document.body.textContent) && !document.querySelector("table.tabela"))));
  f = await faixa("/fidelidade/painel");
  checar("Fidelidade ▸ Painel: abre na REDE, como sempre", f?.escopo === "rede"
    && (await p.$eval("#escolha-lojas", (e) => e.dataset.escolhaLojas).catch(() => null)) === "todas", f);
  pedido = p.waitForRequest((r) => r.url().includes("/fidelidade/painel/resumo") && r.url().includes("lojas=1"), { timeout: 20000 });
  await p.click('[data-escolha-loja="1"]').catch(() => {});
  checar("escolher a loja atual vai à API com o id dela (o vazio aqui é a rede)", !!(await pedido.catch(() => null)));
  f = await faixa("/vales/uso");
  checar("Vales ▸ Uso: da loja, dizendo que o vale vale em todas", f?.escopo === "loja" && /todas as lojas/.test(f.texto), f);
  console.log("\n4. as telas de prioridade média (1.3.74)");
  for (const [caminho, rota] of [["/vendas/painel", "/vendas/painel"], ["/financeiro/painel", "/contas-pagar/painel"],
                                 ["/financeiro/fluxo", "/contas-pagar/fluxo"], ["/financeiro/pagar", "/contas-pagar?"],
                                 ["/etiquetas/painel", "/etiquetas/painel"], ["/patrimonio", "/patrimonio?"],
                                 ["/patrimonio/valor", "/patrimonio/valor"]]) {
    f = await faixa(caminho);
    checar(`${caminho}: abre na loja do seletor, com a escolha`, f?.escopo === "escolha" && f.loja === "1", f);
    await p.waitForSelector('[data-escolha-loja="todas"]', { timeout: 20000 }).catch(() => {});
    pedido = p.waitForRequest((r) => r.url().includes(rota) && r.url().includes("lojas=todas"), { timeout: 20000 });
    await p.click('[data-escolha-loja="todas"]').catch(() => {});
    checar(`${caminho}: a rede vai à API com lojas=todas`, !!(await pedido.catch(() => null)));
  }
  console.log("\n5. as de prioridade baixa (1.3.76): CMV e Reservas ▸ Agenda");
  f = await faixa("/cmv");
  checar("CMV: abre na loja do seletor, com a escolha", f?.escopo === "escolha" && f.loja === "1", f);
  checar("o seletor antigo de Escopo saiu", !(await p.evaluate(() =>
    [...document.querySelectorAll(".rotulo-campo")].some((e) => e.textContent.trim() === "Escopo"))));
  await p.waitForSelector('[data-escolha-loja="todas"]', { timeout: 20000 }).catch(() => {});
  pedido = p.waitForRequest((r) => r.url().includes("/cmv/apuracao") && r.url().includes("lojas=todas"), { timeout: 20000 });
  await p.click('[data-escolha-loja="todas"]').catch(() => {});
  checar("CMV: a rede vai à API com lojas=todas", !!(await pedido.catch(() => null)));
  // ⚠️ (09/12/2026) Fechar é da loja do SELETOR: na rede (ou outra loja) o botão sumiria ou fecharia a loja errada.
  await p.waitForFunction(() => /fechado em|período aberto|fechado em todas/.test(document.body.innerText), { timeout: 20000 }).catch(() => {});
  checar("na rede, sem o botão de fechar — só a situação das lojas", await p.evaluate(() =>
    ![...document.querySelectorAll("button")].some((b) => /^Fechar/.test(b.textContent.trim()))
    && /fechado em|período aberto/.test(document.body.innerText)));
  checar("e o quadro de fechamentos diz que é da loja do seletor",
    await p.evaluate(() => document.body.innerText.includes("Fechamentos da loja do seletor")));
  f = await faixa("/reservas/agenda?visao=dia");
  checar("Agenda: abre na loja do seletor, com a escolha", f?.escopo === "escolha" && f.loja === "1", f);
  await p.waitForSelector(`[data-escolha-loja="${FILIAL}"]`, { timeout: 20000 }).catch(() => {});
  checar("a agenda não oferece a rede (é de uma loja só)", !(await p.$('[data-escolha-loja="todas"]')));
  pedido = p.waitForRequest((r) => r.url().includes("/reservas/agenda?") && r.url().includes(`lojas=${FILIAL}`), { timeout: 20000 });
  await p.click(`[data-escolha-loja="${FILIAL}"]`).catch(() => {});
  checar("a agenda da outra loja vai à API com o id dela", !!(await pedido.catch(() => null)));
  await p.waitForFunction(() => /só para ver/.test(document.body.innerText), { timeout: 15000 }).catch(() => {});
  checar("e diz que é só para ver, sem 'Nova reserva' nem 'Exceção do dia'", await p.evaluate(() =>
    /só para ver/.test(document.body.innerText)
    && ![...document.querySelectorAll("button")].some((b) => ["Nova reserva", "Exceção do dia"].includes(b.textContent.trim()))));

  // A ficha do bem NÃO é tela de escolha (a regra do Patrimônio é exata).
  f = await faixa("/patrimonio/conferencias");
  checar("Patrimônio ▸ Conferência segue da loja (a regra da lista não desce às subpáginas)", f?.escopo === "loja", f);
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
  await desativar();
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
