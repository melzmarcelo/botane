/**
 * Operação simples, etapa 1 (migração 169), no navegador.
 *
 * 🔴 **O local que a tela MOSTRA tem de ser o que ela ENVIA.** Com o produto em dois locais que
 * não o principal, Ajustes mostrava um e enviava outro; na Produção, trocar a receita guardava
 * o destino da anterior. Só se vê comparando a tela com o corpo do POST: aqui ele é
 * interceptado e abortado, e nada é lançado.
 * 🔑 E cada tarefa abre sem erro para quem tem SÓ a chave dela. As regras do servidor são de
 * `api/tests/smoke_operacional.py`.
 *
 *    node scripts/verificar-operacional.mjs   (API na 9200 e web na 3100 de pé)
 */
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";
const MARCA = String(Date.now()).slice(-6);
const SENHA = "tarefa12345";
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
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}), "X-Unidade": "1" },
    body: corpo === undefined ? undefined : JSON.stringify(corpo),
  });
  const t = await r.text();
  return { status: r.status, dados: t ? JSON.parse(t) : null };
}

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const criados = { produtos: [], locais: [], usuarios: [], papeis: [], agenda: [] };
const criar = async (rota, corpo, lista) => {
  const { dados } = await api("POST", rota, corpo, token);
  if (dados?.id) criados[lista].push(dados.id);
  return dados;
};

/** Alguém que só tem estas chaves, já com a senha trocada (a primeira é provisória). */
async function pessoa(nome, chaves) {
  const papel = await criar("/papeis", { nome: `TELA ${nome} ${MARCA}`, permissoes: chaves }, "papeis");
  const email = `tela.${nome}.${MARCA}@exemplo.com.br`;
  await criar("/usuarios", { nome: `Tela ${nome}`, email, senha: SENHA, papeis: [{ id_papel: papel.id }] }, "usuarios");
  const { dados: l } = await api("POST", "/auth/login", { email, senha: SENHA });
  await api("POST", "/auth/trocar-senha", { senha_atual: SENHA, senha_nova: `${SENHA}6` }, l.access_token);
  return (await api("POST", "/auth/login", { email, senha: `${SENHA}6` })).dados;
}

console.log("0. cenário");
const fria = await criar("/locais", { nome: `TELA FRIA ${MARCA}`, tipo: "SECO" }, "locais");
const seca = await criar("/locais", { nome: `TELA SECA ${MARCA}`, tipo: "SECO" }, "locais");
const insumo = (nome) => criar("/produtos", { nome, tipo: "INSUMO", um_estoque: "KG", status: "ATIVO" }, "produtos");
const dois = await insumo(`TELA EM DOIS ${MARCA}`);
const um = await insumo(`TELA EM UM ${MARCA}`);
for (const [p, l] of [[dois, fria], [dois, seca], [um, seca]]) {
  await api("POST", "/estoque/entradas", { id_produto: p.id, quantidade: 5, custo_unitario: 2, id_local: l.id }, token);
}
const preparo = async (nome, local) => {
  const p = await criar("/produtos", { nome, tipo: "PRODUZIDO", um_estoque: "UN", producao_propria: true,
    status: "ATIVO", id_local_padrao: local.id }, "produtos");
  await api("POST", `/produtos/${p.id}/locais`, { id_local: local.id }, token);
  const { dados: f } = await api("POST", "/fichas", { id_produto: p.id, rendimento_qtd: 10, rendimento_um: "UN",
    porcoes: 10, itens: [{ id_insumo: dois.id, qtd_bruta: 1, um: "KG" }] }, token);
  await api("POST", `/fichas/${f.id}/homologar`, {}, token);
  return p;
};
const bolo = await preparo(`TELA BOLO ${MARCA}`, fria);
const torta = await preparo(`TELA TORTA ${MARCA}`, seca);
const agendada = await criar("/producao-agenda", { id_produto: bolo.id, quantidade: 10, medida: "PORCOES" }, "agenda");
checar("o cenário nasce", !!(fria?.id && seca?.id && dois?.id && um?.id && bolo?.id && torta?.id && agendada?.id));

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: true });
try {
  /** Uma página com a sessão dada; guarda (e aborta) os lançamentos e anota as recusas. */
  const abrir = async (sessao, rota, tamanho, { atrasarLocais = 0, atrasarOndeTem = 0 } = {}) => {
    const ctx = await navegador.createBrowserContext();
    const p = await ctx.newPage();
    await p.setViewport(tamanho);
    const est = { enviado: null, recusas: [] };
    await p.setRequestInterception(true);
    p.on("request", (r) => {
      const caminho = new URL(r.url()).pathname;
      if (r.method() === "POST" && /\/estoque\/(transferencias|saidas|entradas|producoes)$/.test(caminho)) {
        est.enviado = JSON.parse(r.postData() ?? "null");
        void r.abort();
      } else {
        // ⚠️ Duas rotas terminam em "/locais": a lista da loja e onde ESTE produto tem saldo.
        const atraso = r.method() !== "GET" ? 0
          : caminho === "/locais" ? atrasarLocais
            : /^\/produtos\/\d+\/locais$/.test(caminho) ? atrasarOndeTem : 0;
        if (atraso) setTimeout(() => void r.continue().catch(() => {}), atraso);
        else void r.continue();
      }
    });
    p.on("response", (r) => { if (r.status() === 403) est.recusas.push(new URL(r.url()).pathname); });
    await p.goto(`${WEB}/login`);
    await p.evaluate((a, b) => {
      localStorage.setItem("botane.access", a);
      localStorage.setItem("botane.refresh", b);
      localStorage.setItem("botane.unidade", "1");
    }, sessao.access_token, sessao.refresh_token);
    // Com os locais atrasados, a espera da rede engoliria o atraso que se quer ver.
    await p.goto(WEB + rota, { waitUntil: atrasarLocais ? "domcontentloaded" : "networkidle2", timeout: 120000 });
    if (!atrasarLocais) await esperar(1000);
    return { p, est, ctx };
  };
  const grande = { width: 1366, height: 1000 };
  const celular = { width: 390, height: 844, isMobile: true, hasTouch: true };

  const buscar = async (p, rotulo, texto) => {
    const campo = `input[aria-label="${rotulo}"]`;
    await p.click(campo, { clickCount: 3 });
    await p.keyboard.press("Backspace");
    await p.type(campo, texto);
    await p.keyboard.press("Tab");
    await p.waitForFunction((c, t) => document.querySelector(c)?.value.includes(t),
      { timeout: 15000 }, campo, texto).catch(() => {});
    await esperar(1500);
  };
  const seletor = (p, id) => p.evaluate((s) => {
    const e = document.querySelector(s);
    return { valor: e?.value, mostra: e?.options[e.selectedIndex]?.textContent ?? "",
             opcoes: [...(e?.options ?? [])].map((o) => o.value).filter(Boolean) };
  }, id);
  // ⚠️ "Transferência" nasce DESABILITADA até os locais chegarem: clicar antes não faz nada, e o
  // roteiro seguia na Entrada, acusando o erro noutro lugar. Espera, clica e CONFERE que mudou.
  const tipo = async (p, nome) => {
    const situacao = (n, quer) => {
      const b = [...document.querySelectorAll("main button[aria-pressed]")]
        .find((x) => x.querySelector("span")?.textContent?.trim() === n);
      return !!b && (quer === "livre" ? !b.disabled : b.getAttribute("aria-pressed") === "true");
    };
    await p.waitForFunction(situacao, { timeout: 15000 }, nome, "livre").catch(() => {});
    await p.evaluate((n) => [...document.querySelectorAll("main button[aria-pressed]")]
      .find((b) => b.querySelector("span")?.textContent?.trim() === n)?.click(), nome);
    const mudou = await p.waitForFunction(situacao, { timeout: 5000 }, nome, "escolhido")
      .then(() => true).catch(() => false);
    if (!mudou) checar(`o tipo mudou para ${nome}`, false, "o botão não ficou escolhido");
    await esperar(500);
  };

  console.log("1. Ajustes: o local mostrado é o enviado");
  {
    const { p, est, ctx } = await abrir(login, "/ajustes", grande);
    await tipo(p, "Transferência");
    await buscar(p, "Buscar produto", `TELA EM DOIS ${MARCA}`);
    let s = await seletor(p, "#ajuste-local");
    checar("com o produto em dois locais, a tela pergunta", s.valor === "" && /escolha/.test(s.mostra), s);
    checar("e só oferece os dois", s.opcoes.length === 2
      && [fria.id, seca.id].every((i) => s.opcoes.includes(String(i))), s.opcoes);
    await p.type("main form input[type=number]", "1");
    const destino = (await seletor(p, "#ajuste-destino")).opcoes
      .find((v) => ![String(fria.id), String(seca.id)].includes(v));
    await p.select("#ajuste-destino", destino);
    await p.click("main form button[type=submit]");
    await esperar(800);
    checar("sem escolher o local, nada é enviado", est.enviado === null, est.enviado);
    await p.select("#ajuste-local", String(seca.id));
    await p.click("main form button[type=submit]");
    await esperar(1200);
    checar("escolhido, o enviado é o que está na tela",
      est.enviado?.id_local_origem === seca.id && est.enviado?.id_local_destino === Number(destino), est.enviado);

    await buscar(p, "Buscar produto", `TELA EM UM ${MARCA}`);
    s = await seletor(p, "#ajuste-local");
    checar("num local só, ele vem escolhido", s.valor === String(seca.id), s);
    await buscar(p, "Buscar produto", `TELA EM DOIS ${MARCA}`);
    s = await seletor(p, "#ajuste-local");
    checar("trocar o produto não guarda o local do anterior", s.valor === "", s);

    await p.select("#ajuste-local", String(fria.id));
    await p.click("main form input[type=number]", { clickCount: 3 });
    await p.type("main form input[type=number]", "50");
    await esperar(400);
    checar("pedir mais do que há avisa antes", !!(await p.$("#ajuste-vai-faltar")));

    await tipo(p, "Entrada");
    s = await seletor(p, "#ajuste-local");
    checar("a entrada continua começando num local", s.valor !== "", s);
    await ctx.close();
  }

  console.log("1b. com a lista de locais lenta, continua valendo");
  {
    const { p, est, ctx } = await abrir(login, "/ajustes", grande, { atrasarLocais: 3000 });
    const botao = () => p.evaluate(() => {
      const b = [...document.querySelectorAll("main button[aria-pressed]")]
        .find((x) => x.querySelector("span")?.textContent?.trim() === "Transferência");
      return b ? (b.disabled ? "bloqueado" : "livre") : "ausente";
    });
    await p.waitForFunction(() => [...document.querySelectorAll("main button[aria-pressed] span")]
      .some((x) => x.textContent?.trim() === "Transferência"), { timeout: 60000 }).catch(() => {});
    const antes = await botao();
    checar("sem os locais, a transferência espera (bloqueada)", antes === "bloqueado", antes);
    await tipo(p, "Transferência");
    await buscar(p, "Buscar produto", `TELA EM DOIS ${MARCA}`);
    const s = await seletor(p, "#ajuste-local");
    checar("quando chegam, ela abre e pergunta o local",
      s.valor === "" && s.opcoes.length === 2, s);
    await p.type("main form input[type=number]", "1");
    const destino = (await seletor(p, "#ajuste-destino")).opcoes
      .find((v) => ![String(fria.id), String(seca.id)].includes(v));
    await p.select("#ajuste-destino", destino);
    await p.select("#ajuste-local", String(fria.id));
    const mostrado = await seletor(p, "#ajuste-local");
    await p.click("main form button[type=submit]");
    await esperar(1200);
    checar("e o enviado é o que está na tela",
      est.enviado?.id_local_origem === Number(mostrado.valor) && Number(mostrado.valor) === fria.id,
      { enviado: est.enviado, mostrado });
    await ctx.close();
  }

  console.log("1c. escolher antes de saber onde o produto está");
  {
    const { p, est, ctx } = await abrir(login, "/ajustes", grande, { atrasarOndeTem: 5000 });
    await tipo(p, "Transferência");
    await buscar(p, "Buscar produto", `TELA EM DOIS ${MARCA}`);
    const cedo = await seletor(p, "#ajuste-local");
    const errado = cedo.opcoes.find((v) => ![String(fria.id), String(seca.id)].includes(v));
    checar("antes da resposta, a lista ainda é a da loja e nada vem escolhido",
      cedo.valor === "" && cedo.opcoes.length > 2 && !!errado, cedo);
    await p.select("#ajuste-local", errado);
    await p.waitForFunction(() => document.querySelectorAll("#ajuste-local option").length === 3,
      { timeout: 15000 }).catch(() => {});
    await esperar(300);
    const tarde = await seletor(p, "#ajuste-local");
    checar("quando a resposta chega, o local errado sai e a tela pergunta de novo",
      tarde.valor === "" && tarde.opcoes.length === 2 && !tarde.opcoes.includes(errado), tarde);
    await p.type("main form input[type=number]", "1");
    await p.select("#ajuste-destino", (await seletor(p, "#ajuste-destino")).opcoes
      .find((v) => ![String(fria.id), String(seca.id)].includes(v)));
    await p.click("main form button[type=submit]");
    await esperar(1000);
    checar("e o errado não é enviado", est.enviado === null, est.enviado);
    await ctx.close();
  }

  console.log("2. Produção: a receita nova não leva o destino da anterior");
  {
    const { p, est, ctx } = await abrir(login, "/producao", grande);
    await p.evaluate(() => [...document.querySelectorAll("nav button")]
      .find((x) => /Registrar o que foi feito/.test(x.textContent ?? ""))?.click());
    await p.waitForSelector("#producao-destino", { timeout: 15000 }).catch(() => {});
    await buscar(p, "Buscar receita", `TELA BOLO ${MARCA}`);
    await p.select("#producao-destino", String(fria.id));
    await buscar(p, "Buscar receita", `TELA TORTA ${MARCA}`);
    checar("o destino volta ao local do produto", (await seletor(p, "#producao-destino")).valor === "");
    await p.type("main form input[type=number]", "1");
    await p.click("main form button[type=submit]");
    await esperar(1200);
    checar("e é isso que vai no pedido", est.enviado?.id_produto === torta.id && est.enviado?.id_local === null,
      est.enviado);
    checar("o histórico começa pelas produções da equipe", await p.evaluate(() =>
      document.querySelector('[data-origem="EQUIPE"]')?.getAttribute("aria-pressed") === "true"));
    await ctx.close();
  }

  console.log("3. Agenda: cancelar pergunta antes");
  {
    const { p, ctx } = await abrir(login, "/producao", grande);
    await p.waitForFunction((n) => document.body.innerText.includes(n), { timeout: 15000 },
      `TELA BOLO ${MARCA}`).catch(() => {});
    await p.evaluate((n) => [...document.querySelectorAll("li")]
      .find((l) => l.textContent?.includes(n))?.querySelector("button.link-acao-erro")?.click(),
    `TELA BOLO ${MARCA}`);
    await esperar(600);
    checar("a janela abre", await p.evaluate(() => /Tirar da agenda\?/.test(document.body.innerText)));
    const { dados: agenda } = await api("GET", "/producao-agenda", undefined, token);
    checar("e a linha continua na agenda", agenda.linhas.some((l) => l.id === agendada.id));
    await ctx.close();
  }

  console.log("4. no celular, cada tarefa abre sem erro só com a chave dela");
  for (const [nome, chaves, rota, pronto] of [
    ["produzir", ["producao.registrar"], "/producao", 'input[aria-label="Buscar receita"]'],
    ["transferir", ["estoque.transferencias"], "/ajustes", "#ajuste-local"],
    ["pedir", ["compras.ordem_solicitar"], "/compras/ordens", "#ordem-produto"],
  ]) {
    const { p, est, ctx } = await abrir(await pessoa(nome, chaves), rota, celular);
    await p.waitForSelector(pronto, { timeout: 15000 }).catch(() => {});
    // ⚠️ "Preso" só se sabe esperando: o formulário aparece antes de o histórico chegar.
    await p.waitForFunction(() => !/Carregando/.test(document.querySelector("main")?.innerText ?? ""),
      { timeout: 15000 }).catch(() => {});
    const tela = await p.evaluate((s) => ({
      pronto: !!document.querySelector(s),
      texto: document.querySelector("main")?.innerText ?? "",
      larga: document.documentElement.scrollWidth > window.innerWidth,
    }), pronto);
    checar(`${nome}: o formulário está na tela`, tela.pronto, tela.texto.slice(0, 200));
    checar(`${nome}: nenhuma recusa, nem "Carregando…" preso`,
      !est.recusas.length && !/não permite|Carregando/.test(tela.texto), est.recusas);
    checar(`${nome}: não rola para o lado`, !tela.larga);
    if (nome === "produzir") {
      checar("produzir: sem a aba da agenda", !/\bAgenda\b/.test(tela.texto), tela.texto.slice(0, 200));
    }
    if (nome === "transferir") {
      await buscar(p, "Buscar produto", `TELA EM DOIS ${MARCA}`);
      const texto = await p.$eval("#ajuste-local", (e) => e.textContent ?? "");
      checar("transferir: vê quanto tem em cada local", /5\s*KG/.test(texto), texto);
    }
    await ctx.close();
  }
} finally {
  await navegador.close();
  for (const i of criados.agenda) await api("DELETE", `/producao-agenda/${i}`, undefined, token);
  for (const i of criados.usuarios) {
    // ⚠️ Excluir usuário é lógico e prende o papel (409): solta antes.
    await api("PUT", `/usuarios/${i}`, { papeis: [] }, token);
    await api("DELETE", `/usuarios/${i}`, undefined, token);
  }
  for (const i of criados.papeis) await api("DELETE", `/papeis/${i}`, undefined, token);
  for (const i of criados.produtos) await api("DELETE", `/produtos/${i}`, undefined, token);
  for (const i of criados.locais) await api("DELETE", `/locais/${i}`, undefined, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
for (const x of falhas) console.log("  -", x);
process.exit(falhas.length ? 1 : 0);
