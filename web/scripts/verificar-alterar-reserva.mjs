/**
 * Alterar a reserva (09/12/2026, pedido do dono: "o cliente pode entrar em contato pedindo ajuste de data, horário,
 * pessoas..."). O "remarcar" da agenda virou "alterar": dia, hora e pessoas, e também nome, telefone, ocasião e as
 * observações. A regra da API está em `api/tests/smoke_reservas_disponibilidade.py` (13c2); aqui, a TELA.
 *
 *    node scripts/verificar-alterar-reserva.mjs     (API na 9200 e o Next na 3100 de pé)
 *
 * ⚠️ Marca uma reserva de teste num dia com vaga e a CANCELA no fim (reserva segura mesa entre rodadas).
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
const espera = (ms) => new Promise((r) => setTimeout(r, ms));

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const marca = Math.random().toString(36).slice(2, 6);

// ⚠️ A base local não tem mesa ativa: um salão de teste com uma mesa de 4, DESATIVADO no fim (mesa com reserva
// não se apaga), como em smoke_reservas_disponibilidade.
const { dados: salao } = await api("POST", "/reservas/saloes", { nome: `Alterar ${marca}` }, token);
await api("POST", "/reservas/mesas", { id_salao: salao.id, nome: `AL${marca}`, lugares: 4, capacidade_max: 4 }, token);

// Um dia nas próximas semanas com horário livre para 2.
let dia = null, hora = null;
for (let d = 3; d < 40 && !dia; d++) {
  const x = new Date(Date.now() + d * 86400000).toISOString().slice(0, 10);
  const { status, dados } = await api("GET", `/reservas/disponibilidade?data=${x}&pessoas=2`, undefined, token);
  const livre = status === 200 && (dados.horarios ?? []).find((h) => h.livre);
  if (livre) { dia = x; hora = livre.hora; }
}
console.log("\n1. uma reserva de teste");
checar("há um dia com vaga para 2 nas próximas semanas", !!dia, dia);
const { status: stNova, dados: nova } = await api("POST", "/reservas",
  { data: dia, hora, pessoas: 2, nome: `Teste alterar ${marca}`, telefone: "(47) 99930-0101" }, token);
checar("a reserva nasce", stNova === 201, nova);

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: true, args: ["--window-size=1400,1000"] });
try {
  const p = await navegador.newPage();
  await p.setViewport({ width: 1400, height: 1000 });
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login", { timeout: 120000 });
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);
  await p.goto(`${WEB}/reservas/agenda?visao=dia&dia=${dia}&modo=lista`, { waitUntil: "networkidle2", timeout: 120000 });

  console.log("\n2. a agenda oferece ALTERAR");
  const linha = `Teste alterar ${marca}`;
  await p.waitForFunction((n) => document.body.innerText.includes(n), { timeout: 30000 }, linha).catch(() => {});
  const clicou = await p.evaluate((n) => {
    const tr = [...document.querySelectorAll("tr")].find((t) => t.innerText.includes(n));
    const b = tr && [...tr.querySelectorAll("button")].find((x) => x.textContent.trim() === "alterar");
    b?.click();
    return !!b;
  }, linha);
  checar("a linha da reserva tem o 'alterar' (não mais 'remarcar')", clicou);
  await p.waitForSelector("#alterar-reserva", { timeout: 15000 }).catch(() => {});
  checar("abre 'Alterar a reserva de …'", await p.evaluate((n) => document.body.innerText.includes(`Alterar a reserva de ${n}`), linha));
  const botao = () => p.evaluate(() => {
    const b = [...document.querySelectorAll("#alterar-reserva button.btn-primario")][0];
    return b ? { texto: b.textContent.trim(), ativo: !b.disabled } : null;
  });
  checar("sem mudar nada, o botão diz que nada mudou", (await botao())?.texto === "Nada mudou ainda", await botao());

  console.log("\n3. o contato e as observações mudam sem escolher horário de novo");
  const digitar = async (rotulo, texto) => {
    const el = await p.$(`#alterar-reserva input[aria-label="${rotulo}"]`);
    // ⚠️ Clique triplo não seleciona tudo num campo controlado; e o Ctrl+A às vezes chega antes do foco (13/12/2026:
    // o nome gravou "Teste alterar XTeste alterado X" e derrubou a promoção). Esvazia pelo setter nativo + `input`,
    // que é o que o React escuta, e confere que ficou vazio antes de digitar.
    await el.click();
    await el.evaluate((e) => {
      const nativo = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
      nativo.call(e, "");
      e.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await p.waitForFunction((e) => e.value === "", { timeout: 3000 }, el).catch(() => {});
    if (texto) await el.type(texto);
  };
  await digitar("nome de quem reserva", `Teste alterado ${marca}`);
  await digitar("telefone de quem reserva", "(47) 99930-0202");
  await digitar("observação da reserva", "cadeirinha");
  await digitar("observação interna da reserva", "cliente ligou pedindo ajuste");
  checar("o botão vira 'Salvar alterações'", (await botao())?.texto === "Salvar alterações" && (await botao())?.ativo, await botao());
  await p.evaluate(() => [...document.querySelectorAll("#alterar-reserva button.btn-primario")][0].click());
  await espera(1500);
  const { dados: ag } = await api("GET", `/reservas/agenda?data=${dia}`, undefined, token);
  const r = (ag.reservas ?? []).find((x) => x.id === nova.id) ?? {};
  checar("gravou nome, telefone e as duas observações",
    r.nome === `Teste alterado ${marca}` && /99930-?0202|999300202/.test(r.telefone ?? "")
    && r.observacao_cliente === "cadeirinha" && r.observacao_interna === "cliente ligou pedindo ajuste", r);
  checar("sem mexer na hora nem na mesa", r.hora === hora && !!r.mesas, r);
  checar("e a agenda mostra o nome novo", await p.evaluate((n) => document.body.innerText.includes(n), `Teste alterado ${marca}`));

  console.log("\n4. mudar o número de pessoas pede o horário de novo");
  await p.evaluate((n) => {
    const tr = [...document.querySelectorAll("tr")].find((t) => t.innerText.includes(n));
    [...tr.querySelectorAll("button")].find((x) => x.textContent.trim() === "alterar")?.click();
  }, `Teste alterado ${marca}`);
  await p.waitForSelector("#alterar-reserva", { timeout: 15000 }).catch(() => {});
  const mais = await p.evaluate(() => {
    const b = document.querySelector('#alterar-reserva button[aria-label="3 pessoas"]');
    b?.click();
    return !!b;
  });
  if (mais) {
    await espera(400);
    checar("com outra quantidade, o botão pede um horário", (await botao())?.texto === "Escolha um horário", await botao());
  } else {
    checar("o seletor de pessoas está no formulário", await p.$('#alterar-reserva [aria-label*="pessoas"]') !== null);
  }
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
  if (nova?.id) await api("PUT", `/reservas/${nova.id}/status`, { status: "CANCELADA" }, token);
  if (salao?.id) await api("PUT", `/reservas/saloes/${salao.id}`, { ativo: false }, token);
}
console.log(`\n${ok} passaram, ${falhas.length} falharam`);
for (const f of falhas) console.log(`  - ${f}`);
process.exit(falhas.length ? 1 : 0);
