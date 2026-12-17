/**
 * O cardápio do site na estrutura do LeadsFood, nas cores da casa (pedido do dono, 30/11/2026).
 *
 * Confere: a capa com a logo, os cartões numerados das seções, os círculos das partes (e as
 * pílulas, quando nenhuma tem foto), a barra fixa que acende a parte que está na tela, as três
 * visualizações, a busca no cardápio inteiro, o prato aberto (com o "voltar" fechando só ele), o
 * pedido de dentro do prato, e que nada rola para o lado.
 *
 * 🔑 **Não precisa de servidor nenhum**: o `site/index.html` e as respostas da API saem daqui,
 * por interceptação. É o desenho que se confere; os dados reais estão nos outros roteiros.
 *
 *    node scripts/verificar-cardapio-layout.mjs [--capturas pasta]
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const AQUI = path.dirname(fileURLToPath(import.meta.url));
const HTML = fs.readFileSync(path.join(AQUI, "..", "..", "site", "index.html"), "utf8");
const SITE = "http://127.0.0.1:3100/portal/?loja=1";
const iCap = process.argv.indexOf("--capturas");
const CAPTURAS = iCap > 0 ? process.argv[iCap + 1] : null;
if (CAPTURAS) fs.mkdirSync(CAPTURAS, { recursive: true });

let ok = 0;
const falhas = [];
const checar = (nome, cond, detalhe = "") => {
  if (cond) { ok++; console.log(`  ok   ${nome}`); }
  else { falhas.push(nome); console.log(`  FALHA ${nome} ${typeof detalhe === "string" ? detalhe : JSON.stringify(detalhe)}`); }
};
const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

let proximo = 1;
const item = (nome, preco, foto = null, extra = {}) => ({
  id: proximo++, nome, preco, foto, descricao: `Descrição de ${nome}`, adicionais: [],
  destaque: false, esgotado: false, escolhas: null, nao_cobrar: false, ...extra });
const sub = (id, nome, itens, foto = null) => ({ id, nome, descricao: null, foto, itens });
const comTexto = (s, descricao) => ({ ...s, descricao });
const varios = (prefixo, n, foto = null) =>
  Array.from({ length: n }, (_, i) => item(`${prefixo} ${i + 1}`, 10 + i, i % 2 ? foto : null));

const CARDAPIO = {
  nome: "Cardápio Teste", contato: true, whatsapp: "99999990101", cartoes: [],
  pedidos: { retirada: true, entrega: false, pagamentos: ["RETIRADA"] },
  categorias: [
    { id: 1, nome: "Menu Principal", descricao: "Pratos com ingredientes frescos.", foto: "/arquivos/menu.jpg", itens: [],
      subcategorias: [
        sub(11, "Pra Dividir", [item("Moela", 29, "/arquivos/moela.jpg"), item("Pão e manteiga", 12),
          item("Batata esgotada", 22, null, { esgotado: true })], "/arquivos/dividir.jpg"),
        comTexto(sub(12, "Brunch", varios("Ovos", 6, "/arquivos/ovos.jpg")), "a partir das 11:00"),
        sub(13, "Saladas", [item("Salada da casa", 35)]),
      ] },
    { id: 2, nome: "Bebidas", descricao: null, foto: null, itens: [],
      subcategorias: [sub(21, "Cafés", varios("Café", 5)), sub(22, "Vinhos Tintos", [item("Cabernet", 120)])] },
    { id: 3, nome: "Doces", descricao: null, foto: null, itens: varios("Doce", 12), subcategorias: [] },
  ],
};
const RESPOSTAS = {
  "/casa": { casa: "Botané Deli e Café", dias: ["Ter"], estado: "", whatsapp: null, logo_url: null, fidelidade: false, reservas_no_site: false },
  "/catalogos": [{ id: 1, nome: CARDAPIO.nome, origem: "PRODUTOS", exige_cadastro: false, arquivo_url: null, cardapio_vivo: false, capa: null }],
  "/catalogos/1": CARDAPIO,
};
const FOTO = `<svg xmlns="http://www.w3.org/2000/svg" width="800" height="600"><rect width="800" height="600" fill="#d9a066"/><circle cx="400" cy="300" r="220" fill="#f3ead8"/><circle cx="400" cy="300" r="130" fill="#b5482e"/></svg>`;
const fotosPedidas = [];

async function abrir(navegador, largura, escuro = false) {
  const p = await navegador.newPage();
  await p.setViewport({ width: largura, height: 800 });
  await p.emulateMediaFeatures([{ name: "prefers-color-scheme", value: escuro ? "dark" : "light" },
                                { name: "prefers-reduced-motion", value: "reduce" }]);
  await p.setExtraHTTPHeaders({ "Accept-Language": "pt-BR" });
  await p.evaluateOnNewDocument(() => Object.defineProperty(navigator, "language", { get: () => "pt-BR" }));
  p.erros = [];
  p.on("pageerror", (e) => p.erros.push(e.message));
  await p.setRequestInterception(true);
  p.on("request", (r) => {
    const u = new URL(r.url());
    const cors = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*" };
    if (u.protocol === "data:") return r.continue();
    if (u.port === "3100") return r.respond({ contentType: "text/html; charset=utf-8", body: HTML });
    if (u.port === "9200" && u.pathname.startsWith("/arquivos/")) {
      fotosPedidas.push(u.pathname + u.search);
      return r.respond({ contentType: "image/svg+xml", headers: cors, body: FOTO });
    }
    if (u.port === "9200") {
      const corpo = RESPOSTAS[u.pathname.replace(/^\/publico\/1/, "")];
      return r.respond({ status: corpo ? 200 : 404, contentType: "application/json", headers: cors,
                         body: JSON.stringify(corpo ?? { detail: "fora do teste" }) });
    }
    if (u.hostname.endsWith("googleapis.com") || u.hostname.endsWith("gstatic.com")) return r.continue();
    return r.abort();
  });
  await p.goto(SITE, { waitUntil: "load" });
  await p.waitForSelector("#itens .cartao-catalogo", { timeout: 15000 });
  await p.evaluate(() => document.querySelector("#itens .cartao-catalogo").click());
  await p.waitForSelector('[data-tela="cardapio"][data-ativa] .secao', { timeout: 10000 });
  await esperar(500);
  return p;
}
const captura = (p, nome) => CAPTURAS && p.screenshot({ path: path.join(CAPTURAS, `${nome}.png`) });
const semRolar = (p) => p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
const rolarAte = async (p, sel) => {
  await p.evaluate((s) => {
    const e = document.querySelector(s);
    window.scrollTo({ top: e.getBoundingClientRect().top + window.scrollY - 125, behavior: "instant" });
  }, sel);
  await esperar(300);
};

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"] });
try {
  const p = await abrir(navegador, 390);

  console.log("1. a entrada do cardápio");
  const entrada = await p.evaluate(() => ({
    titulo: document.querySelector("#t-cardapio").textContent,
    casa: document.querySelector("#casa-do-cardapio").textContent,
    marca: document.querySelector("#marca-cardapio").textContent.trim(),
    numeros: [...document.querySelectorAll(".secao .numero")].map((n) => n.textContent),
    comFoto: [...document.querySelectorAll(".secao")].map((s) => s.classList.contains("com-foto")),
    acessar: document.querySelector(".acessar").textContent,
    contato: !document.querySelector('[data-tela="cardapio"] .contato-catalogo').hidden,
  }));
  checar("a capa traz a logo, o nome da casa e o do cardápio",
    entrada.titulo === "Cardápio Teste" && entrada.casa === "Botané Deli e Café" && !!entrada.marca, entrada);
  checar("as seções são cartões numerados", entrada.numeros.join() === "01,02,03", entrada.numeros);
  checar("com foto quando há, e no verde da casa quando não há", entrada.comFoto.join() === "true,false,false", entrada.comFoto);
  checar("a seta mantém o texto 'Acessar ›' para o leitor de tela", entrada.acessar === "Acessar ›", entrada.acessar);
  checar("o 'Fale conosco' continua na capa", entrada.contato);
  // ⚠️ (08/12) A foto pode ser pedida depois do "load" (carregamento tardio): espera até 10 s antes de olhar.
  for (let i = 0; i < 40 && !fotosPedidas.length; i++) await esperar(250);
  checar("as fotos são pedidas no tamanho da tela (?w=)", fotosPedidas.length > 0 && fotosPedidas.every((f) => /\?w=\d+$/.test(f)), fotosPedidas);
  checar("nada rola para o lado", await semRolar(p));
  await captura(p, "1-entrada");

  console.log("\n2. dentro da seção");
  await p.click(".secao");
  await p.waitForSelector('[data-tela="secao"][data-ativa] .prato', { timeout: 5000 });
  await esperar(500);
  const secao = await p.evaluate(() => ({
    circulos: [...document.querySelectorAll("#tira-subcategorias .bolha")].length,
    nomes: [...document.querySelectorAll("#tira-subcategorias button")].map((b) => b.textContent),
    acesa: document.querySelector('#tira-subcategorias [aria-current="true"]')?.textContent,
    solida: document.querySelector("#barra-secao").classList.contains("solida"),
    ver: document.querySelector('[data-tela="secao"]').dataset.ver,
    larguraFoto: Math.round(document.querySelector(".prato .foto").getBoundingClientRect().width),
    esgotado: !!document.querySelector(".prato .esgotado"),
  }));
  checar("as partes aparecem em círculos, com o nome", secao.circulos === 3 && secao.nomes[0] === "Pra Dividir", secao);
  checar("a primeira parte começa acesa", secao.acesa === "Pra Dividir", secao.acesa);
  checar("no alto da página a barra fica por cima da capa, sem fundo", secao.solida === false);
  // ⚠️ 1.3.152 (16/12, pedido do dono): o cardápio do app abre em LISTA; grade e fotos grandes ficam nos botões.
  checar("abre em lista (a visualização padrão desde a 1.3.152)", secao.ver === "lista", secao);
  checar("o esgotado continua marcado", secao.esgotado);
  const textos = await p.$$eval("#pratos .grupo", (gs) => gs.map((g) => g.querySelector(".texto-grupo")?.textContent ?? ""));
  checar("a parte com texto mostra o texto; a sem texto, nada", textos.join("|") === "|a partir das 11:00|", textos);
  checar("nada rola para o lado na seção", await semRolar(p));
  await captura(p, "2-secao");

  console.log("\n3. a barra fixa");
  await rolarAte(p, "#grupo-1");
  const fixa = await p.evaluate(() => ({
    solida: document.querySelector("#barra-secao").classList.contains("solida"),
    topo: Math.round(document.querySelector("#barra-secao").getBoundingClientRect().top),
    faixa: getComputedStyle(document.querySelector("#pilulas-fixas")).display,
    acesa: document.querySelector('#pilulas-fixas [aria-current="true"]')?.textContent,
  }));
  checar("ao rolar, a barra fica no topo, com fundo e com as partes", fixa.solida && fixa.topo === 0 && fixa.faixa === "flex", fixa);
  checar("e acende a parte que está na tela", fixa.acesa === "Brunch", fixa);
  await captura(p, "3-barra-fixa");
  await p.evaluate(() => window.scrollTo({ top: document.documentElement.scrollHeight, behavior: "instant" }));
  await esperar(300);
  checar("no fim da página acende a última parte, mesmo curta",
    await p.$eval('#pilulas-fixas [aria-current="true"]', (b) => b.textContent) === "Saladas");
  checar("o botão de voltar ao topo aparece e sobe", await p.$eval("#subir", (b) => !b.hidden));
  await p.click("#subir");
  await p.waitForFunction(() => window.scrollY === 0, { timeout: 5000 }).catch(() => {});
  checar("a página voltou ao topo", await p.evaluate(() => window.scrollY === 0));

  console.log("\n4. as três visualizações");
  await p.click('[data-visao="lista"]');
  checar("lista: a foto fica pequena, ao lado do nome", await p.evaluate(() => {
    const f = document.querySelector(".prato .foto").getBoundingClientRect();
    const n = document.querySelector(".prato .nome").getBoundingClientRect();
    return Math.round(f.width) === 116 && n.left > f.right;
  }));
  checar("lista: nada rola para o lado", await semRolar(p));
  await rolarAte(p, "#grupo-0");
  await captura(p, "4-lista");
  await p.click('[data-visao="grade"]');
  const grade = await p.evaluate(() => {
    const pr = [...document.querySelectorAll("#grupo-0 .prato")];
    const r = pr.map((x) => x.getBoundingClientRect());
    return { total: pr.length, mesmaLinha: r.every((x) => Math.abs(x.top - r[0].top) < 1),
             quadrado: Math.abs(r[0].width - r[0].height) < 1,
             semFoto: getComputedStyle(pr[1].querySelector(".linha1")).display };
  });
  checar("grade: três quadros por linha", grade.total === 3 && grade.mesmaLinha && grade.quadrado, grade);
  checar("grade: o prato SEM foto continua aparecendo, com nome e preço", grade.semFoto === "flex", grade);
  checar("grade: nada rola para o lado", await semRolar(p));
  await captura(p, "5-grade");

  console.log("\n5. o prato aberto");
  await p.click("#grupo-0 .prato .abrir-prato");
  await p.waitForSelector("#prato-aberto[open]", { timeout: 5000 });
  await esperar(300);
  const aberto = await p.$eval("#prato-aberto", (d) => d.innerText);
  checar("mostra a parte, o nome, o preço e a descrição",
    ["Pra Dividir", "Moela", "29,00", "Descrição de Moela"].every((x) => aberto.includes(x)), aberto);
  await captura(p, "6-prato");
  await p.click("#prato-aberto .adicionar");
  checar("dá para pedir dali mesmo", await p.$eval("#barra-carrinho", (b) => !b.hidden && b.innerText.includes("29,00")));
  const antes = await p.evaluate(() => window.scrollY);
  await p.goBack({ waitUntil: "domcontentloaded", timeout: 3000 }).catch(() => {});
  await esperar(400);
  checar("o 'voltar' do celular fecha só o prato e fica na seção", await p.evaluate(() =>
    !document.querySelector("#prato-aberto").open && document.body.dataset.telaAtual === "secao"));
  await p.click("#grupo-0 .prato .abrir-prato");
  await p.waitForSelector("#prato-aberto[open]", { timeout: 5000 });
  await p.click("#prato-aberto .fechar-prato");
  await esperar(500);
  const depois = await p.evaluate(() => ({ y: window.scrollY, tela: document.body.dataset.telaAtual,
                                           aberto: document.querySelector("#prato-aberto").open }));
  checar("o X fecha e a página fica onde estava", !depois.aberto && depois.tela === "secao" && Math.abs(depois.y - antes) < 2,
    { antes, depois });

  console.log("\n6. a busca");
  await p.click("#abrir-busca");
  await p.type("#busca-cardapio", "pao");
  await esperar(200);
  const buscar = () => p.$$eval("#resultado-busca .prato .nome", (ns) => ns.map((n) => n.textContent));
  checar("sem acento acha 'Pão e manteiga'", (await buscar()).join() === "Pão e manteiga", await buscar());
  checar("e esconde a seção enquanto busca", await p.$eval("#corpo-secao", (c) => getComputedStyle(c).display === "none"));
  const trocarBusca = async (texto) => {
    await p.$eval("#busca-cardapio", (i) => { i.value = ""; });
    await p.type("#busca-cardapio", texto);
    await esperar(200);
  };
  await trocarBusca("tinto");
  checar("acha em OUTRA seção, pelo nome da parte", (await buscar()).join() === "Cabernet"
    && (await p.$eval("#resultado-busca", (c) => c.innerText)).includes("Bebidas · Vinhos Tintos"), await buscar());
  await captura(p, "7-busca");
  await trocarBusca("xyzxyz");
  checar("sem resultado, avisa", (await p.$eval("#resultado-busca", (c) => c.innerText)).includes("Nada encontrado"));
  await p.click("#fechar-busca");
  checar("fechar a busca traz a seção de volta", await p.evaluate(() =>
    getComputedStyle(document.querySelector("#corpo-secao")).display !== "none"
    && document.querySelector("#resultado-busca").hidden));

  console.log("\n7. seções sem foto e sem partes");
  await p.evaluate(() => abrirSecao(1));
  await esperar(400);
  checar("partes sem foto nenhuma viram pílulas, e não círculos vazios", await p.evaluate(() =>
    document.querySelector("#tira-subcategorias").classList.contains("sem-fotos")
    && !document.querySelector("#tira-subcategorias .bolha")));
  checar("a visualização escolhida continua valendo", await p.$eval('[data-tela="secao"]', (t) => t.dataset.ver) === "grade");
  await captura(p, "8-sem-foto");
  await p.evaluate(() => abrirSecao(2));
  await esperar(400);
  checar("seção sem partes: sem tira, e a barra fixa leva às outras seções", await p.evaluate(() =>
    document.querySelector("#tira-subcategorias").hidden
    && [...document.querySelectorAll("#pilulas-fixas button")].map((b) => b.textContent).join() === "Menu Principal,Bebidas,Doces"
    && document.querySelector('#pilulas-fixas [aria-current="true"]').textContent === "Doces"));
  checar("sem erro de JavaScript", p.erros.length === 0, p.erros);
  await p.close();

  console.log("\n8. celular estreito, computador e modo escuro");
  for (const [largura, escuro] of [[320, false], [1280, false], [390, true]]) {
    const q = await abrir(navegador, largura, escuro);
    const nome = `${largura}${escuro ? " no escuro" : ""}`;
    const naEntrada = await semRolar(q);
    if (escuro) await captura(q, "9-escuro-entrada");
    await q.click(".secao");
    await esperar(500);
    let cabe = naEntrada;
    for (const v of ["lista", "grade", "foto"]) {
      await q.click(`[data-visao="${v}"]`);
      cabe = cabe && await semRolar(q);
    }
    checar(`${nome}: nada rola para o lado, em nenhuma visualização`, cabe);
    checar(`${nome}: os botões da barra cabem na coluna`, await q.evaluate(() => {
      const b = document.querySelector("#barra-secao").getBoundingClientRect();
      return [...document.querySelectorAll("#barra-secao button")].filter((x) => x.offsetParent && !x.closest(".pilulas"))
        .every((x) => { const r = x.getBoundingClientRect(); return r.left >= b.left && r.right <= b.right + 1; });
    }));
    await captura(q, `9-${nome.replace(/ /g, "-")}`);
    checar(`${nome}: sem erro de JavaScript`, q.erros.length === 0, q.erros);
    await q.close();
  }
} catch (e) {
  falhas.push(`estourou: ${e.message}`);
  console.log(`  FALHA estourou: ${e.stack}`);
} finally {
  await navegador.close();
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
falhas.forEach((f) => console.log(`  - ${f}`));
process.exit(falhas.length ? 1 : 0);
