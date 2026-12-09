/**
 * Vales vendidos pelo SITE (173): a loja liga a venda e a chave Pix; o cliente escolhe o vale no
 * site, vê o Pix (QR e copia e cola), envia o comprovante; a loja vê na Emissão, confirma, e o
 * cliente acompanha.
 *
 * 🔑 Pedido do dono (02/12/2026). As regras são de `api/tests/smoke_vales_emissao.py` (seção 10);
 * aqui se confere a TELA, dos dois lados.
 * ⚠️ A configuração do site é da casa: lida antes e devolvida no fim. Os vales e a cliente desta
 * rodada saem por SQL (o sistema não apaga vale).
 *
 *    node scripts/verificar-vales-site.mjs     (API na 9200 e o Next na 3100 de pé)
 *    BOTANE_API e BOTANE_WEB trocam os endereços (o site em /portal fala com a API irmã da porta).
 */
import { execFileSync } from "node:child_process";
import path from "node:path";
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
const MARCA = String(Date.now()).slice(-6);
const NOME = `Vale site ${MARCA}`;
const FONE = `4797${String(Date.now()).slice(-7)}`;
let ok = 0;
const falhas = [];
const checar = (nome, cond, detalhe = "") => {
  if (cond) { ok++; console.log(`  ok   ${nome}`); }
  else { falhas.push(nome); console.log(`  FALHA ${nome} ${typeof detalhe === "string" ? detalhe : JSON.stringify(detalhe)}`); }
};
const esperar = (ms) => new Promise((r) => setTimeout(r, ms));
/** Com `FOTOS=<pasta>`, guarda a tela inteira nos pontos principais (para conferir o visual). */
const foto = async (pagina, nome) => {
  if (!process.env.FOTOS) return;
  await pagina.bringToFront();
  await pagina.screenshot({ path: path.join(process.env.FOTOS, `${nome}.png`), fullPage: true });
};

async function api(metodo, caminho, corpo, token, bruto) {
  const r = await fetch(API + caminho, {
    method: metodo,
    headers: { ...(bruto ? {} : { "Content-Type": "application/json" }), "X-Unidade": "1",
               ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: bruto ?? (corpo === undefined ? undefined : JSON.stringify(corpo)),
  });
  const texto = await r.text();
  let dados = null;
  try { dados = texto ? JSON.parse(texto) : null; } catch { dados = texto.slice(0, 200); }
  return { status: r.status, dados };
}

/** SQL pela própria API (o `get_cursor` lê o `api/.env`). */
function sql(codigo, ...args) {
  const pastaApi = path.join(import.meta.dirname, "..", "..", "api");
  execFileSync("python", ["-c", "import sys; from database import get_cursor\nwith get_cursor() as cur:\n" + codigo,
                          ...args.map(String)], { cwd: pastaApi, stdio: "inherit" });
}
const zerarTentativas = () => sql("    cur.execute('DELETE FROM reserva_tentativas')");

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const { dados: parametros } = await api("GET", "/unidades/1/parametros", undefined, token);
if (!parametros.reservas_ligado) await api("PUT", "/unidades/1/parametros", { reservas_ligado: true }, token);
const { dados: configAntes } = await api("GET", "/vales/site", undefined, token);
const { dados: lojas } = await api("GET", "/unidades?incluir_inativas=true", undefined, token);
const lojaAntes = lojas.find((l) => l.id === 1) ?? {};

const ontem = new Date(Date.now() - 86400000).toISOString().slice(0, 10);
const { status: stModelo, dados: modelo } = await api("POST", "/vales/modelos", {
  nome: NOME, vigencia_de: ontem, vigencia_ate: null, valores: [80, 150], validade_meses: 6, no_site: true,
  campos: [{ campo: "VALOR", x: 25, y: 10, largura: 50, tamanho: 8 },
           { campo: "CODIGO", x: 25, y: 60, largura: 50, tamanho: 6 }],
}, token);
if (stModelo !== 201) { console.log("não criou o modelo:", stModelo, modelo); process.exit(1); }

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1300, height: 950 } });
try {
  const p = await navegador.newPage();
  const erros = [];
  p.on("pageerror", (e) => erros.push(String(e)));
  await p.goto(WEB + "/login");
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  const png = Buffer.from(await p.evaluate(() => {
    const c = document.createElement("canvas");
    c.width = 1200; c.height = 800;
    const x = c.getContext("2d");
    x.fillStyle = "#e9dcc8";
    x.fillRect(0, 0, 1200, 800);
    return c.toDataURL("image/png").split(",")[1];
  }), "base64");
  const form = new FormData();
  form.append("arquivo", new Blob([png], { type: "image/png" }), "arte.png");
  const { status: stImagem } = await api("POST", `/vales/modelos/${modelo.id}/imagem`, undefined, token, form);
  checar("o modelo de teste fica pronto e marcado para o site", stImagem === 200 && modelo.no_site === true, stImagem);

  // 🔑 189: a chave Pix é do CADASTRO DA LOJA; a Venda pelo site só a mostra.
  console.log("1. a chave Pix no cadastro da loja, e a loja liga a venda");
  const digitar = async (sel, texto) => {
    await p.click(sel);
    await p.keyboard.down("Control"); await p.keyboard.press("KeyA"); await p.keyboard.up("Control");
    await p.keyboard.press("Backspace");
    await p.type(sel, texto);
  };
  await p.goto(`${WEB}/lojas/1`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#loja-pix-chave", { timeout: 30000 });
  await p.select("#loja-pix-tipo", "TELEFONE");
  await digitar("#loja-pix-chave", "(47) 98888-0000");
  await digitar("#loja-pix-recebedor", "Botane Teste");
  await digitar("#loja-pix-cidade", "Blumenau");
  await Promise.all([p.waitForNavigation({ waitUntil: "networkidle2", timeout: 20000 }).catch(() => {}),
                     p.click("#loja-salvar")]);
  await p.waitForSelector("#loja-pix-chave", { timeout: 20000 });
  checar("o cadastro da loja grava a chave no formato do Pix",
    await p.$eval("#loja-pix-chave", (i) => i.value) === "+5547988880000", await p.$eval("#loja-pix-chave", (i) => i.value));

  await p.goto(`${WEB}/vales/site`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#site-pix-da-loja", { timeout: 30000 });
  checar("o menu tem Vales ▸ Venda pelo site", !!(await p.$('a[href="/vales/site"]')));
  checar("a Venda pelo site mostra a chave da loja, sem campo para digitar",
    (await p.$eval("#site-pix-da-loja", (d) => d.textContent)).includes("+5547988880000") && !(await p.$("#site-chave")));
  checar("e leva ao cadastro da loja para trocar",
    await p.$eval("#site-ir-loja", (a) => a.getAttribute("href")) === "/lojas/1");
  checar("o modelo de teste aparece 'no site'",
    await p.$eval(`#site-modelos [data-modelo="${modelo.id}"]`, (li) => li.textContent.includes("no site")).catch(() => false));
  if (!(await p.$eval("#site-ligado", (c) => c.checked))) await p.click("#site-ligado");
  await digitar("#site-instrucoes", `Recado ${MARCA}`);
  await p.click("#gravar-site");
  checar("grava a venda ligada",
    await p.waitForFunction(() => /Venda pelo site gravada/.test(document.body.innerText), { timeout: 10000 })
      .then(() => true).catch(() => false));
  await p.goto(`${WEB}/vales/${modelo.id}`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#vale-no-site", { timeout: 20000 });
  checar("no cadastro do modelo, 'Vender pelo site' marcado", await p.$eval("#vale-no-site", (c) => c.checked));

  console.log("\n2. o cliente compra pelo site");
  zerarTentativas();
  const { status: stCli } = await api("POST", "/publico/1/cliente", {
    telefone: FONE, nome: `Cliente ${MARCA}`, genero: "FEMININO", cidade: "Blumenau", nascimento: "1991-03-04",
    aceite_termo: true });
  checar("a cliente de teste tem cadastro no site", stCli === 200, stCli);
  const s = await navegador.newPage();
  s.on("pageerror", (e) => erros.push("site: " + String(e)));
  await s.setViewport({ width: 420, height: 900 });
  await s.goto(`${WEB}/portal/?loja=1`, { waitUntil: "networkidle2" });
  await s.waitForSelector("#ir-vale", { timeout: 20000 }).catch(() => {});
  checar("o início do site mostra o atalho Vale-presente", !!(await s.$("#ir-vale")));
  checar("e NÃO mostra 'Meus vales' (05/12: só dentro do vale-presente)", !(await s.$("#ir-meus-vales")));
  await foto(s, "1-inicio");
  await s.click("#ir-vale");
  await s.waitForSelector('[data-tela="quem"][data-ativa]', { timeout: 10000 });
  checar("pede o telefone primeiro", (await s.$eval("#t-quem", (h) => h.textContent)) === "Vale-presente");
  zerarTentativas();
  await s.type("#fone", FONE);
  await s.click("#avancar");
  await s.waitForSelector('[data-tela="vale"][data-ativa]', { timeout: 10000 });
  await s.waitForSelector("#vale-valores button", { timeout: 10000 });
  checar("'Meus vales' fica no topo do vale-presente (antes da escolha do valor)",
    await s.evaluate(() => {
      const m = document.querySelector("#vale-ir-meus"), v = document.querySelector("#vale-valores");
      return !!m && !!(m.compareDocumentPosition(v) & Node.DOCUMENT_POSITION_FOLLOWING);
    }));
  // Com outros modelos da casa no site, escolhe o desta rodada.
  if (!(await s.$eval("#vale-modelos", (d) => d.hidden))) await s.click(`#vale-modelos button[data-valor="${modelo.id}"]`);
  const valores = await s.$$eval("#vale-valores button", (bs) => bs.map((b) => b.textContent.trim()));
  checar("mostra os valores do modelo", valores.join("|") === "R$ 80,00|R$ 150,00", valores);
  await s.waitForFunction(() => { const i = document.querySelector("#vale-arte"); return i && i.complete && i.naturalWidth > 0; },
                          { timeout: 10000 }).catch(() => {});
  checar("e a arte do modelo (carregada)", await s.$eval("#vale-arte", (i) => !i.hidden && i.naturalWidth > 0),
    await s.$eval("#vale-arte", (i) => i.src));
  await foto(s, "2-escolher");
  await s.click("#vale-pedir");
  await esperar(300);
  checar("sem escolher o valor, avisa", /Escolha o valor/.test(await s.$eval("#aviso-vale", (d) => d.textContent)));
  await s.click('#vale-valores button[data-valor="150"]');
  await s.type("#vale-recebe", "Rui");
  // 🔑 199 (08/12/2026): sem escolher o cartão, o site não deixa pedir.
  zerarTentativas();
  await s.click("#vale-pedir");
  await esperar(300);
  checar("sem escolher o cartão, avisa", /cartão online ou físico/.test(await s.$eval("#aviso-vale", (d) => d.textContent)));
  await s.click('#vale-cartao button[data-valor="FISICO"]');
  zerarTentativas();
  await s.click("#vale-pedir");
  await s.waitForSelector('[data-tela="vale-pix"][data-ativa]', { timeout: 10000 });
  checar("abre o Pix com o valor e para quem",
    /R\$ 150,00/.test(await s.$eval("#recibo-vale", (d) => d.textContent))
    && /Rui/.test(await s.$eval("#recibo-vale", (d) => d.textContent)));
  await s.waitForFunction(() => { const i = document.querySelector("#vale-qr"); return i && i.complete && i.naturalWidth > 0; },
                          { timeout: 10000 }).catch(() => {});
  checar("o QR do Pix carrega", await s.$eval("#vale-qr", (i) => i.naturalWidth > 0));
  const copia = await s.$eval("#vale-copia", (t) => t.value);
  checar("o copia e cola tem a chave da casa e o valor",
    copia.startsWith("000201") && copia.includes("+5547988880000") && copia.includes("5406150.00"), copia);
  checar("mostra o recado da casa", (await s.$eval("#vale-instrucoes", (d) => d.textContent)).includes(`Recado ${MARCA}`));
  await foto(s, "3-pix");
  await s.click("#vale-copiar");
  await esperar(300);
  checar("copiar avisa", /copiado/i.test(await s.$eval("#aviso-vale-pix", (d) => d.textContent)));

  // O comprovante: a mesma imagem de teste, escolhida no seletor.
  const caminhoComprovante = path.join(import.meta.dirname, "..", ".comprovante-teste.png");
  (await import("node:fs")).writeFileSync(caminhoComprovante, png);
  zerarTentativas();
  const entrada = await s.$("#vale-arquivo");
  await entrada.uploadFile(caminhoComprovante);
  await s.evaluate(() => document.querySelector("#vale-arquivo").dispatchEvent(new Event("change", { bubbles: true })));
  await s.waitForFunction(() => /Comprovante recebido/.test(document.querySelector("#situacao-vale").textContent),
                          { timeout: 15000 }).catch(() => {});
  (await import("node:fs")).rmSync(caminhoComprovante, { force: true });
  checar("envia o comprovante, e a tela diz que a casa vai conferir",
    /Comprovante recebido/.test(await s.$eval("#situacao-vale", (d) => d.textContent)),
    await s.$eval("#aviso-vale-pix", (d) => d.textContent));
  checar("o botão passa a 'Trocar o comprovante'",
    (await s.$eval("#vale-enviar-comprovante", (b) => b.textContent)) === "Trocar o comprovante");
  zerarTentativas();
  await s.reload({ waitUntil: "networkidle2" });
  await s.waitForSelector('[data-tela="vale-pix"][data-ativa]', { timeout: 15000 }).catch(() => {});
  checar("o F5 volta à mesma compra", /R\$ 150,00/.test(await s.$eval("#recibo-vale", (d) => d.textContent)));
  zerarTentativas();
  await s.click("#voltar-vale-pix");
  await s.waitForSelector("#lista-meus-vales [data-vale]", { timeout: 10000 }).catch(() => {});
  const meus = await s.$$eval("#lista-meus-vales [data-vale]", (l) => l.map((x) => x.textContent));
  checar("'Meus vales' mostra a compra com o comprovante enviado",
    meus.length === 1 && /Comprovante enviado/.test(meus[0]), meus);

  console.log("\n3. a loja confere e confirma");
  // ⚠️ Aba de fundo não desenha quadro: o clique do puppeteer espera um e trava.
  await p.bringToFront();
  await p.goto(`${WEB}/vales/emissao?situacao=AGUARDANDO`, { waitUntil: "networkidle2" });
  const cartao = '[data-emitido][data-origem="SITE"]';
  await p.waitForSelector(cartao, { timeout: 20000 }).catch(() => {});
  checar("o filtro do alerta abre só os que esperam pagamento",
    await p.$eval("#filtro-situacao", (sel) => sel.value) === "AGUARDANDO");
  const texto = await p.$eval(cartao, (li) => li.textContent).catch(() => "");
  checar("o pedido do site vem primeiro, com 'pelo site', o comprador e o comprovante",
    /pelo site/.test(texto) && texto.includes(`Cliente ${MARCA}`) && /Comprovante enviado/.test(texto)
    && !!(await p.$(`${cartao}[data-situacao="AGUARDANDO"] [data-comprovante="sim"]`)), texto.slice(0, 300));
  await foto(p, "4-emissao");
  // ⚠️ A aba nova travaria o navegador sem tela: o window.open devolve uma aba de mentira, e confere-se
  // o arquivo que iria para ela.
  await p.evaluate(() => { window.open = () => { window.__aba = { location: {}, close() {} }; return window.__aba; }; });
  await p.click(`${cartao} [data-acao="comprovante"]`);
  await p.waitForFunction(() => String(window.__aba?.location?.href ?? "").startsWith("blob:"), { timeout: 10000 }).catch(() => {});
  const comprovante = await p.evaluate(async () => {
    const href = window.__aba?.location?.href;
    if (!href) return null;
    const b = await (await fetch(href)).blob();
    return { tipo: b.type, tamanho: b.size };
  });
  checar("'ver o comprovante' abre a imagem enviada", comprovante && comprovante.tipo === "image/png" && comprovante.tamanho > 0,
    comprovante);
  await p.click(`${cartao} [data-acao="confirmar"]`);
  await p.waitForSelector("#confirmar-forma", { timeout: 10000 });
  checar("na confirmação, a forma já vem Pix e a referência aparece",
    await p.$eval("#confirmar-forma", (sel) => sel.value) === "PIX"
    && /VALE\d+/.test(await p.evaluate(() => document.querySelector("[role=dialog], dialog")?.textContent ?? document.body.innerText))
    && !!(await p.$("#confirmar-ver-comprovante")));
  await p.click("#confirmar-gravar");
  await p.waitForFunction(() => /Pagamento confirmado/.test(document.body.innerText), { timeout: 10000 }).catch(() => {});
  await p.select("#filtro-situacao", "");
  await p.select("#filtro-origem", "SITE");
  await esperar(1200);
  checar("confirmado, o vale do site fica pago, pronto para enviar pelo WhatsApp",
    !!(await p.$(`${cartao}[data-situacao="ATIVO"] [data-acao="whatsapp"]`)));

  console.log("\n4. o cliente acompanha");
  await s.bringToFront();
  zerarTentativas();
  await s.click("#lista-meus-vales [data-vale] button");
  await s.waitForSelector('[data-tela="vale-pix"][data-ativa]', { timeout: 10000 });
  zerarTentativas();
  await s.reload({ waitUntil: "networkidle2" });
  await s.waitForFunction(() => /Pagamento confirmado/.test(document.querySelector("#situacao-vale")?.textContent ?? ""),
                          { timeout: 10000 }).catch(() => {});
  checar("vê 'Pagamento confirmado' e a data de uso, sem o Pix",
    /Pagamento confirmado/.test(await s.$eval("#situacao-vale", (d) => d.textContent))
    && /Usar até/.test(await s.$eval("#situacao-vale", (d) => d.textContent))
    && await s.$eval("#bloco-pix", (d) => d.hidden));
  // 🔴 03/12/2026, decisão do dono: o vale PAGO mostra o código inteiro no site (e o saldo em destaque).
  checar("o código do vale pago aparece no site (decisão do dono), com o saldo",
    await s.evaluate(() => !!document.querySelector("#recibo-vale .codigo-vale")?.textContent.trim()
      && !!document.querySelector("#recibo-vale .saldo-vale")));
  checar("e a referência do Pix (VALE…) sai do recibo do vale pago",
    !(await s.$eval("#recibo-vale", (d) => /Referência VALE/.test(d.textContent))));

  checar("nenhum erro de JavaScript nas telas", !erros.length, erros);
} finally {
  await navegador.close();
  sql("    cur.execute('DELETE FROM vales WHERE id_modelo = %s', (int(sys.argv[1]),))\n"
      + "    cur.execute('DELETE FROM reserva_clientes WHERE id_unidade = 1 AND telefone = %s', (sys.argv[2],))",
      modelo.id, FONE);
  await api("DELETE", `/vales/modelos/${modelo.id}`, undefined, token);
  const { ligado, instrucoes } = configAntes;
  await api("PUT", "/vales/site", { ligado: false, instrucoes }, token);
  // 189: a chave da loja volta a ser a de antes (e só então a venda volta ao estado de antes).
  await api("PUT", "/unidades/1", { pix_tipo_chave: lojaAntes.pix_tipo_chave ?? null, pix_chave: lojaAntes.pix_chave ?? null,
                                    pix_recebedor: lojaAntes.pix_recebedor ?? null, pix_cidade: lojaAntes.pix_cidade ?? null }, token);
  if (ligado) await api("PUT", "/vales/site", { ligado, instrucoes }, token);
  if (!parametros.reservas_ligado) await api("PUT", "/unidades/1/parametros", { reservas_ligado: false }, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
for (const f of falhas) console.log("  -", f);
process.exit(falhas.length ? 1 : 0);
