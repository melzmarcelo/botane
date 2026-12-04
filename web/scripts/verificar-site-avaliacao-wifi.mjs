/**
 * Site do cliente: "Avalie a gente no Google" discreto, o Wi-Fi para quem tem cadastro e o "Como chegar" pelo link do
 * lugar (186, 04/12/2026, pedidos do dono).
 *
 *    node scripts/verificar-site-avaliacao-wifi.mjs     (API na 9200 e o Next na 3100 de pé)
 *
 * ⚠️ Grava o link de avaliação, o do mapa e o Wi-Fi na loja 1 e devolve os valores de antes no `finally`.
 */
import { execFileSync } from "node:child_process";
import path from "node:path";
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const SITE = "http://127.0.0.1:3100/portal/?loja=1";
const AVALIACAO = "https://www.google.com/maps/place/Teste/@-26.86,-49.09,17z/data=!9m1!1b1?entry=ttu";
const MAPA = "https://www.google.com/maps/place/Teste/@-26.860097,-49.0962933,17z?entry=ttu";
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
function sql(codigo) {
  return execFileSync("python", ["-c", "from database import get_cursor\nwith get_cursor() as cur:\n" + codigo],
                      { cwd: path.join(import.meta.dirname, "..", "..", "api"), encoding: "utf8" }).trim();
}

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const { dados: lojas } = await api("GET", "/unidades", undefined, token);
const antes = lojas.find((l) => l.id === 1);
const telefone = sql("    cur.execute(\"SELECT telefone FROM reserva_clientes WHERE telefone IS NOT NULL AND (id_unidade = 1 OR id_unidade IS NULL) ORDER BY id LIMIT 1\")\n    print(cur.fetchone()['telefone'])");

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 390, height: 844 } });
try {
  const r = await api("PUT", "/unidades/1", { google_avaliacao_url: AVALIACAO, maps_url: MAPA, wifi_rede: "Botane Clientes",
                                              wifi_senha: "cafe1234" }, token);
  checar("a loja aceita links longos do Google (186) e o link do lugar", r.status === 200, r);

  console.log("\n1. a API pública");
  const { dados: casa } = await api("GET", "/publico/1/casa");
  checar("a casa traz o link do lugar, a avaliação e só o 'tem Wi-Fi' (sem a senha)",
    casa.maps_url === MAPA && casa.avaliacao_url === AVALIACAO && casa.tem_wifi === true && !JSON.stringify(casa).includes("cafe1234"));
  checar("o Wi-Fi para telefone sem cadastro: 403",
    (await api("POST", "/publico/1/wifi", { telefone: "(11) 90000-0001" })).status === 403);
  const w = await api("POST", "/publico/1/wifi", { telefone });
  checar("para quem tem cadastro: a rede e a senha", w.status === 200 && w.dados.senha === "cafe1234", w);

  console.log("\n2. a tela");
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(e.message));
  await p.goto(SITE, { waitUntil: "networkidle2" });
  await p.evaluate(() => sessionStorage.removeItem("botane.sessao"));
  await p.reload({ waitUntil: "networkidle2" });
  await p.waitForFunction(() => document.querySelector("#linha-dias")?.textContent !== "…", { timeout: 20000 }).catch(() => {});
  const av = await p.evaluate(() => {
    const a = document.querySelector("#avaliar-google");
    return { visivel: !!a && !a.hidden, href: a?.getAttribute("href"), logoAbaixo: a?.previousElementSibling?.id };
  });
  checar("o botão discreto de avaliação aparece logo abaixo do 'Fale com a gente', com o link",
    av.visivel && av.href === AVALIACAO && av.logoAbaixo === "ir-contato", av);
  checar("sem cadastro, o Wi-Fi não aparece", await p.$eval("#wifi-casa", (d) => d.hidden));
  await p.evaluate((tel) => sessionStorage.setItem("botane.sessao",
    JSON.stringify({ eu: { telefone: tel, cadastrado: true, identificado: true } })), telefone);
  await p.reload({ waitUntil: "networkidle2" });
  await p.waitForFunction(() => !document.querySelector("#wifi-casa").hidden, { timeout: 15000 }).catch(() => {});
  const wifi = await p.$eval("#wifi-casa", (d) => ({ visivel: !d.hidden, texto: d.innerText }));
  checar("com cadastro, o Wi-Fi aparece embaixo, com a rede e a senha",
    wifi.visivel && wifi.texto.includes("Botane Clientes") && wifi.texto.includes("cafe1234"), wifi);
  await p.evaluate(() => { if (typeof ir === "function") ir("contato"); });
  await p.waitForSelector("#como-chegar", { timeout: 8000 }).catch(() => {});
  checar("o 'Como chegar' leva ao link do lugar cadastrado",
    await p.$eval("#como-chegar", (a) => a.getAttribute("href")).catch(() => null) === MAPA);
  checar("nenhum erro de JavaScript", erros.length === 0, erros);
} finally {
  await navegador.close();
  await api("PUT", "/unidades/1", { google_avaliacao_url: antes?.google_avaliacao_url ?? null, maps_url: antes?.maps_url ?? null,
                                    wifi_rede: antes?.wifi_rede ?? null, wifi_senha: antes?.wifi_senha ?? null }, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((x) => console.log(`  - ${x}`));
process.exit(falhas.length ? 1 : 0);
