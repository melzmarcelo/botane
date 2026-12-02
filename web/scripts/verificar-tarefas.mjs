/**
 * As tarefas da equipe no celular (migração 172): a tela simples, e cada tarefa do começo ao
 * fim. As regras do servidor são de `api/tests/smoke_tarefas.py`; aqui se prova o que só a tela
 * sabe: o que aparece, o que é ENVIADO, e o que acontece sem internet.
 *
 *    node scripts/verificar-tarefas.mjs   (API na 9200 e web na 3100 de pé)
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
const criados = { produtos: [], locais: [], usuarios: [], papeis: [], agenda: [], inventarios: [], pedidos: [], unidades: [] };
const criar = async (rota, corpo, lista) => {
  const { dados, status } = await api("POST", rota, corpo, token);
  if (dados?.id) criados[lista].push(dados.id);
  else console.log("  !! não criou", rota, status, JSON.stringify(dados));
  return dados;
};

async function pessoa(nome, chaves, simples = true) {
  const papel = await criar("/papeis", { nome: `TEL ${nome} ${MARCA}`, permissoes: chaves, tela_simples: simples }, "papeis");
  const email = `tel.${nome}.${MARCA}@exemplo.com.br`;
  await criar("/usuarios", { nome: `Ana ${nome}`, email, senha: SENHA, papeis: [{ id_papel: papel.id }] }, "usuarios");
  const { dados: l } = await api("POST", "/auth/login", { email, senha: SENHA });
  await api("POST", "/auth/trocar-senha", { senha_atual: SENHA, senha_nova: `${SENHA}6` }, l.access_token);
  return (await api("POST", "/auth/login", { email, senha: `${SENHA}6` })).dados;
}

console.log("0. cenário");
const loc = {};
for (const n of ["A", "B", "C"]) loc[n] = await criar("/locais", { nome: `TEL ${n} ${MARCA}`, tipo: "SECO" }, "locais");
const insumo = (nome) => criar("/produtos", { nome: `${nome} ${MARCA}`, tipo: "INSUMO", um_estoque: "KG", status: "ATIVO" }, "produtos");
const dois = await insumo("TEL DOIS");
const um = await insumo("TEL UM");
for (const [p, l, q] of [[dois, loc.A, 20], [dois, loc.B, 8], [um, loc.A, 5.25]]) {
  await api("POST", "/estoque/entradas", { id_produto: p.id, quantidade: q, custo_unitario: 2, id_local: l.id }, token);
}
const bolo = await criar("/produtos", { nome: `TEL PÃO ${MARCA}`, tipo: "PRODUZIDO", um_estoque: "UN",
  producao_propria: true, status: "ATIVO", id_local_padrao: loc.C.id }, "produtos");
const { dados: ficha } = await api("POST", "/fichas", { id_produto: bolo.id, rendimento_qtd: 65, rendimento_um: "UN",
  porcoes: 65, itens: [{ id_insumo: um.id, qtd_bruta: 0.5, um: "KG" }] }, token);
await api("POST", `/fichas/${ficha.id}/homologar`, {}, token);
const hoje = new Date().toLocaleDateString("sv-SE");
const agendada = await criar("/producao-agenda", { id_produto: bolo.id, quantidade: 130, data_prevista: hoje }, "agenda");
const inv = await criar("/inventarios", { locais: [loc.A.id, loc.B.id], produtos: [dois.id, um.id], cega: true }, "inventarios");
checar("o cenário nasce", !!(loc.C?.id && bolo?.id && ficha?.id && agendada?.id && inv?.id));

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: true });
const fotos = process.env.BOTANE_FOTOS;
try {
  const abrir = async (sessao, rota, tamanho = { width: 390, height: 844, isMobile: true, hasTouch: true }) => {
    const ctx = await navegador.createBrowserContext();
    const p = await ctx.newPage();
    await p.setViewport(tamanho);
    const est = { enviados: [], recusas: [], cair: null, erros: [] };
    p.on("pageerror", (e) => est.erros.push(String(e).slice(0, 200)));
    await p.setRequestInterception(true);
    p.on("request", (r) => {
      const caminho = new URL(r.url()).pathname;
      if (r.method() === "POST" && /\/tarefas\/(produzir|transferir|pedir|perda)$/.test(caminho)) {
        est.enviados.push(JSON.parse(r.postData() ?? "null"));
      }
      if (est.cair?.(r, caminho)) void r.abort("internetdisconnected");
      else void r.continue();
    });
    p.on("response", (r) => { if (r.status() === 403) est.recusas.push(new URL(r.url()).pathname); });
    await p.goto(`${WEB}/login`, { timeout: 120000 });
    await p.evaluate((a, b) => {
      localStorage.setItem("botane.access", a);
      localStorage.setItem("botane.refresh", b);
      localStorage.setItem("botane.unidade", "1");
    }, sessao.access_token, sessao.refresh_token);
    await p.goto(WEB + rota, { waitUntil: "networkidle2", timeout: 120000 });
    await esperar(800);
    return { p, est, ctx };
  };
  const texto = (p, s = "main") => p.evaluate((x) => document.querySelector(x)?.innerText ?? "", s);
  const tocar = async (p, s) => {
    await p.waitForSelector(s, { timeout: 15000 }).catch(() => {});
    await p.evaluate((x) => document.querySelector(x)?.click(), s);
    await esperar(500);
  };
  const digitar = async (p, s, v) => {
    await p.waitForSelector(s, { timeout: 15000 }).catch(() => {});
    // ⚠️ Ctrl+A, e não clique triplo: ele deixou o "9" no campo, e "1" virou "19".
    await p.focus(s);
    await p.keyboard.down("Control"); await p.keyboard.press("a"); await p.keyboard.up("Control");
    await p.keyboard.press("Backspace");
    await p.type(s, v);
    await esperar(400);
    const ficou = await p.$eval(s, (e) => e.value).catch(() => v);
    if (ficou !== v) checar(`o campo ${s} ficou com o que foi digitado`, false, { v, ficou });
  };
  const ate = (p, f, ...a) => p.waitForFunction(f, { timeout: 15000 }, ...a).then(() => true).catch(() => false);
  const foto = (p, nome) => (fotos ? p.screenshot({ path: `${fotos}/${nome}.png` }) : null);
  /** Cabe na largura, todo alvo tem pelo menos 44px, e o botão principal está na tela. */
  const bemNoCelular = async (p, nome) => {
    const m = await p.evaluate(() => {
      const pequenos = [...document.querySelectorAll("main button, main a.btn, #barra-navegacao a")]
        .filter((b) => { const r = b.getBoundingClientRect(); return r.width > 2 && r.height > 2 && r.height < 43.5; })
        .map((b) => b.textContent.trim());
      // ⚠️ O BOTÃO mais baixo do rodapé, e não a borda do painel: o painel passa alguns pixels
      // por trás da barra de tarefas, e é o botão que não pode ficar tapado.
      const pe = [...document.querySelectorAll("#tarefa-rodape button")].pop()?.getBoundingClientRect();
      const barra = document.querySelector("#barra-navegacao")?.getBoundingClientRect();
      return { larga: document.documentElement.scrollWidth > window.innerWidth, pequenos,
               pe: !pe || (pe.bottom <= window.innerHeight && (!barra || pe.bottom <= barra.top)),
               medidas: { botao: pe?.bottom, barra: barra?.top } };
    });
    checar(`${nome}: cabe no celular, com alvos grandes e o botão à vista`,
      !m.larga && !m.pequenos.length && m.pe, m);
  };

  console.log("1. a tela simples");
  const equipe = await pessoa("equipe", ["producao.registrar", "estoque.transferencias",
    "estoque.transferencia_receber", "compras.ordem_solicitar", "estoque.inventario"]);
  {
    const { p, est, ctx } = await abrir(equipe, "/");
    checar("abre nas tarefas", await ate(p, () => location.pathname === "/tarefas"), p.url());
    await p.waitForSelector("#tarefas-lista", { timeout: 15000 }).catch(() => {});
    const v = await p.evaluate(() => ({
      tarefas: [...document.querySelectorAll("[data-tarefa]")].map((x) => x.dataset.tarefa),
      menu: !!document.querySelector("aside"),
      botaoMenu: !!document.querySelector('[aria-label="Abrir menu"]'),
      barra: [...document.querySelectorAll("#barra-navegacao a")].map((x) => x.textContent.trim()),
    }));
    checar("mostra só as tarefas da pessoa",
      ["produzir", "transferir", "pedir", "contar"].every((t) => v.tarefas.includes(t))
      && !v.tarefas.includes("perda") && !v.tarefas.includes("nota"), v.tarefas);
    checar("sem menu lateral nem botão dele", !v.menu && !v.botaoMenu, v);
    checar("a barra de baixo são as tarefas",
      v.barra.join("|") === "Tarefas|Produzir|Transferir|Pedir|Contar", v.barra);
    checar("diz que há produção na agenda", /na agenda de hoje/.test(await texto(p)));
    checar("nenhuma recusa nem erro na tela", !est.recusas.length && !est.erros.length, est);
    await bemNoCelular(p, "tarefas");
    await foto(p, "tarefas");
    await ctx.close();
  }
  {
    const so = await pessoa("umatarefa", ["producao.registrar"]);
    const { p, ctx } = await abrir(so, "/");
    checar("com uma tarefa só, abre direto nela",
      await ate(p, () => location.pathname === "/tarefas/produzir"), p.url());
    await ctx.close();
    const comum = await pessoa("comum", ["estoque.saldos"], false);
    const b = await abrir(comum, "/");
    checar("papel sem a marca continua na tela completa",
      b.p.url().endsWith("/") && !!(await b.p.$("aside")), b.p.url());
    await b.ctx.close();
    const c = await abrir(equipe, "/", { width: 1366, height: 900 });
    await ate(c.p, () => location.pathname === "/tarefas");
    checar("no computador, a barra de tarefas também aparece", await c.p.evaluate(() => {
      const n = document.querySelector("#barra-navegacao");
      return !!n && getComputedStyle(n).display !== "none" && !document.querySelector("#menu-busca");
    }));
    await c.ctx.close();
  }

  console.log("2. produzir");
  {
    const { p, est, ctx } = await abrir(equipe, "/tarefas/produzir");
    await digitar(p, "#produzir-busca", `pao ${MARCA}`);
    checar("“pao” acha “PÃO”", !!(await p.$(`[data-receita="${bolo.id}"]`)));
    await digitar(p, "#produzir-busca", "");
    await p.evaluate(() => {
      const c = document.querySelector("#produzir-busca");
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(c, "");
      c.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await esperar(400);
    checar("a agenda vem primeiro", !!(await p.$(`[data-agenda="${agendada.id}"]`)));
    await digitar(p, "#produzir-busca", `TEL ${MARCA}`);
    await tocar(p, `[data-receita="${bolo.id}"]`);
    await tocar(p, '[data-receitas="2"]');
    checar("mostra a conta antes: 2 receitas = 130 UN",
      await ate(p, () => /2 receitas = 130\s*UN/.test(document.querySelector("#produzir-conta")?.innerText ?? "")),
      await texto(p, "#produzir-conta"));
    checar("e diz onde entra", (await texto(p, "#produzir-destino")).includes(`TEL C ${MARCA}`));
    await bemNoCelular(p, "produzir");
    await foto(p, "produzir");
    await tocar(p, "#produzir-outra");
    await tocar(p, '[data-medida="PORCOES"]');
    checar("trocar a medida zera o número e trava o botão", await p.evaluate(() =>
      document.querySelector('input[aria-label="Quantidade"]')?.value === ""
      && document.querySelector("#produzir-enviar")?.disabled));
    await digitar(p, 'input[aria-label="Quantidade"]', "65");
    await ate(p, () => !document.querySelector("#produzir-enviar")?.disabled);

    // Sem resposta: a pessoa toca de novo e a chave é a MESMA, mesmo recarregando a página.
    est.cair = (r, c) => r.method() === "POST" && c.endsWith("/tarefas/produzir");
    await tocar(p, "#produzir-enviar");
    checar("sem internet, avisa que pode tocar de novo sem duplicar",
      await ate(p, () => /não vai duplicar/.test(document.body.innerText)));
    await p.reload({ waitUntil: "networkidle2" });
    await esperar(800);
    checar("recarregar não perde o que foi escolhido",
      await ate(p, () => document.querySelector('input[aria-label="Quantidade"]')?.value === "65"));
    est.cair = null;
    await ate(p, () => !document.querySelector("#produzir-enviar")?.disabled);
    await tocar(p, "#produzir-enviar");
    checar("produz, e diz o que aconteceu", await ate(p, (m) =>
      (document.querySelector("#tarefa-pronto")?.innerText ?? "").includes(`TEL PÃO ${m}`), MARCA),
      await texto(p));
    checar("a chave foi a mesma nas duas tentativas",
      est.enviados.length === 2 && est.enviados[0].chave === est.enviados[1].chave, est.enviados);
    await tocar(p, "#tarefa-desfazer");
    checar("“Errei, desfazer” desfaz na hora", await ate(p, () => /Desfeito:/.test(document.body.innerText)));
    checar("nenhum erro na tela", !est.erros.length && !est.recusas.length, est);
    await ctx.close();
  }
  {
    const { p, est, ctx } = await abrir(equipe, "/tarefas/produzir");
    await tocar(p, `[data-agenda="${agendada.id}"]`);
    checar("a da agenda abre na quantidade planejada", await ate(p, () =>
      document.querySelector('input[aria-label="Quantidade"]')?.value === "130"));
    await ate(p, () => !document.querySelector("#produzir-enviar")?.disabled);
    await tocar(p, "#produzir-enviar");
    await p.waitForSelector("#tarefa-pronto", { timeout: 15000 }).catch(() => {});
    checar("e cumpre a linha", est.enviados[0]?.id_agenda === agendada.id
      && Number(est.enviados[0]?.quantidade) === 130, est.enviados);
    await p.goto(`${WEB}/tarefas`, { waitUntil: "networkidle2" });
    await p.waitForSelector("#tarefas-feitos", { timeout: 15000 }).catch(() => {});
    checar("aparece em “O que eu fiz hoje”", (await texto(p, "#tarefas-feitos")).includes(`TEL PÃO ${MARCA}`));
    await tocar(p, "[data-desfazer]");
    checar("e se desfaz dali também", await ate(p, () => /desfeito/.test(
      document.querySelector("#tarefas-feitos")?.innerText ?? "")));
    await ctx.close();
  }

  console.log("3. transferir");
  {
    const { p, est, ctx } = await abrir(equipe, "/tarefas/transferir");
    await tocar(p, "#transferir-todos");
    await tocar(p, `[data-destino="${loc.C.id}"]`);
    await digitar(p, "#transferir-busca", `TEL UM ${MARCA}`);
    await tocar(p, `[data-achado="${um.id}"]`);
    await p.waitForSelector(`[data-item="${um.id}"]`, { timeout: 15000 }).catch(() => {});
    checar("num local só, a origem vem escolhida e à vista",
      (await texto(p, `[data-item="${um.id}"]`)).includes(`TEL A ${MARCA}`));
    checar("sem a quantidade, não dá para seguir",
      await p.evaluate(() => document.querySelector("#transferir-conferir")?.disabled));
    await tocar(p, `[data-tudo="${um.id}"]`);
    await digitar(p, "#transferir-busca", `TEL DOIS ${MARCA}`);
    await tocar(p, `[data-achado="${dois.id}"]`);
    await p.waitForSelector("#transferir-origem [data-local]", { timeout: 15000 }).catch(() => {});
    checar("em dois locais, PERGUNTA de onde sai", await p.evaluate((a, b) =>
      [...document.querySelectorAll("#transferir-origem [data-local]")].map((x) => Number(x.dataset.local))
        .sort().join() === [a, b].sort().join(), loc.A.id, loc.B.id), await texto(p, "#transferir-origem"));
    await foto(p, "transferir-origem");
    await tocar(p, `#transferir-origem [data-local="${loc.B.id}"]`);
    await digitar(p, `[data-item="${dois.id}"] input`, "50");
    checar("avisa que é mais do que há ali",
      /mais do que o sistema tem/.test(await texto(p, `[data-item="${dois.id}"]`)));
    await digitar(p, `[data-item="${dois.id}"] input`, "1,5");
    await bemNoCelular(p, "transferir");
    await tocar(p, "#transferir-conferir");
    const resumo = await texto(p, "#transferir-resumo");
    checar("confere antes, dizendo de onde sai cada um",
      resumo.includes(`sai de TEL A ${MARCA}`) && resumo.includes(`sai de TEL B ${MARCA}`)
      && /1,5\s*KG/.test(resumo), resumo);
    await foto(p, "transferir-confere");
    await tocar(p, "#transferir-enviar");
    await p.waitForSelector("#tarefa-pronto", { timeout: 15000 }).catch(() => {});
    const env = est.enviados[0];
    checar("um envio só, com a origem que estava na tela",
      est.enviados.length === 1 && env.id_local_destino === loc.C.id && env.itens.length === 2
      && env.itens.find((i) => i.id_produto === dois.id)?.id_local_origem === loc.B.id
      && env.itens.find((i) => i.id_produto === um.id)?.id_local_origem === loc.A.id, est.enviados);
    checar("“Tudo” manda o saldo exato",
      env?.itens.find((i) => i.id_produto === um.id)?.quantidade === 5.25, env?.itens);
    await tocar(p, "#tarefa-desfazer");
    checar("e desfaz", await ate(p, () => /Desfeito:/.test(document.body.innerText)));
    checar("nenhum erro na tela", !est.erros.length && !est.recusas.length, est);
    await ctx.close();
  }

  console.log("4. pedir compra");
  {
    const { p, est, ctx } = await abrir(equipe, "/tarefas/pedir");
    await digitar(p, "#pedir-busca", `TEL DOIS ${MARCA}`);
    await tocar(p, `[data-achado="${dois.id}"]`);
    await p.waitForSelector(`[data-pedido="p${dois.id}"]`, { timeout: 15000 }).catch(() => {});
    await digitar(p, `[data-pedido="p${dois.id}"] input[inputmode="decimal"]`, "3");
    await tocar(p, "#pedir-escrever");
    await digitar(p, "#pedir-nome", `Pano ${MARCA}`);
    await tocar(p, "#pedir-juntar");
    await tocar(p, '[data-urgencia="HOJE"]');
    await bemNoCelular(p, "pedir");
    await foto(p, "pedir");
    await tocar(p, "#pedir-enviar");
    await p.waitForSelector("#tarefa-pronto", { timeout: 15000 }).catch(() => {});
    const env = est.enviados[0];
    checar("um envio só, com a urgência em todos",
      est.enviados.length === 1 && env?.itens.length === 2
      && env.itens.every((i) => i.urgencia === "HOJE"), est.enviados);
    await p.goto(`${WEB}/tarefas/pedidos`, { waitUntil: "networkidle2" });
    checar("Meus pedidos mostra os dois, esperando aprovação", await ate(p, (m) =>
      [...document.querySelectorAll("[data-meu-pedido]")].filter((x) =>
        x.innerText.includes(m) && /Esperando aprovação/.test(x.innerText)).length === 2, MARCA), await texto(p));
    criados.pedidos.push(...await p.$$eval("[data-meu-pedido]", (l) => l.map((x) => Number(x.dataset.meuPedido))));
    await p.goto(`${WEB}/tarefas/pedir`, { waitUntil: "networkidle2" });
    await digitar(p, "#pedir-busca", `TEL DOIS ${MARCA}`);
    await tocar(p, `[data-achado="${dois.id}"]`);
    checar("pedir de novo avisa do pedido em aberto, e não soma sozinho",
      await ate(p, () => {
        const r = document.querySelector("[data-repetido]");
        return !!r && [...r.querySelectorAll("button")].find((b) => /à parte/.test(b.textContent))
          ?.getAttribute("aria-pressed") === "true";
      }), await texto(p));
    checar("nenhum erro na tela", !est.erros.length && !est.recusas.length, est);
    await ctx.close();
  }

  console.log("5. contar, sem internet e com outra pessoa");
  {
    const { p, est, ctx } = await abrir(equipe, `/tarefas/contar/${inv.id}`);
    await p.waitForSelector("#contar-proximo", { timeout: 15000 }).catch(() => {});
    const contando = () => p.evaluate(() => document.querySelector("[data-contando]")?.dataset.contando ?? "");
    const primeiro = await contando();
    checar("abre no primeiro produto, com o campo pronto",
      !!primeiro && await p.evaluate(() => document.activeElement?.getAttribute("inputmode") === "decimal"));
    checar("contagem cega: o saldo do sistema não aparece", !/20\s*KG|5,25/.test(await texto(p)));
    checar("“Próximo” só com número", await p.evaluate(() => document.querySelector("#contar-proximo").disabled));
    await bemNoCelular(p, "contar");
    await foto(p, "contar");
    await p.type('input[aria-label="Quanto tem?"]', "4");
    await p.keyboard.press("Enter");
    await esperar(600);
    const segundo = await contando();
    checar("o Enter grava e vai para o próximo", segundo && segundo !== primeiro, { primeiro, segundo });
    checar("e diz que está gravado", await ate(p, () => /Tudo gravado/.test(
      document.querySelector("#contar-sinal")?.innerText ?? "")), await texto(p, "#contar-sinal"));

    est.cair = (r, c) => r.method() === "PUT" && c.includes("/contagem");
    await tocar(p, "#contar-nao-tem");
    checar("sem internet, avança e diz que está esperando", (await contando()) !== segundo
      && await ate(p, () => /Esperando internet: 1/.test(document.querySelector("#contar-sinal")?.innerText ?? "")),
      await texto(p, "#contar-sinal"));
    await p.reload({ waitUntil: "networkidle2" });
    await esperar(800);
    checar("recarregar não perde o número que esperava", await ate(p, () =>
      /Esperando internet: 1|Gravando: 1/.test(document.querySelector("#contar-sinal")?.innerText ?? "")),
      await texto(p, "#contar-sinal"));
    est.cair = null;
    checar("a internet volta e ele sai sozinho", await ate(p, () => /Tudo gravado/.test(
      document.querySelector("#contar-sinal")?.innerText ?? "")), await texto(p, "#contar-sinal"));
    const ver = async (chave) => {
      const { dados } = await api("GET", `/inventarios/${inv.id}`, undefined, token);
      return dados.itens.find((i) => `${i.id_produto}:${i.id_local}` === chave)?.qtd_contada;
    };
    checar("“Não tem” gravou zero", Number(await ver(segundo)) === 0 && (await ver(segundo)) !== null, await ver(segundo));

    const terceiro = await contando();
    const [idP, idL] = terceiro.split(":").map(Number);
    await api("PUT", `/inventarios/${inv.id}/contagem`,
      { itens: [{ id_produto: idP, id_local: idL, qtd_contada: 7, um: "KG" }] }, token);
    await p.type('input[aria-label="Quanto tem?"]', "9");
    await tocar(p, "#contar-proximo");
    checar("outra pessoa contou antes: pergunta, mostrando os dois números", await ate(p, () => {
      const r = document.querySelector("[data-resolver]")?.innerText ?? "";
      return /já contou/.test(r) && /7/.test(r) && /9/.test(r);
    }), await texto(p));
    checar("e ainda não trocou", Number(await ver(terceiro)) === 7);
    await foto(p, "contar-conflito");
    await tocar(p, "[data-usar-meu]");
    await ate(p, () => !document.querySelector("[data-resolver]"));
    await esperar(800);
    checar("“Usar o meu” troca", Number(await ver(terceiro)) === 9, await ver(terceiro));

    // Pula o que falta: pulado não vira zero, e aparece na lista do fim.
    if (await p.$("#contar-pular")) {
      await tocar(p, "#contar-pular");
      if (await p.$("#contar-lista")) await tocar(p, "#contar-lista");
    }
    checar("a lista do fim mostra o que falta, uma parte por local",
      /Falta contar|Tudo contado/.test(await texto(p)) && await p.evaluate(() =>
        [...document.querySelectorAll("[data-contar]")].every((b) =>
          b.closest("[data-local-da-lista]")?.querySelector("h3")?.textContent)), await texto(p));
    await tocar(p, "#contar-terminei");
    checar("“Terminei” avisa o gestor",
      await ate(p, () => /gestor/.test(document.querySelector("#tarefa-pronto")?.innerText ?? "")), await texto(p));
    const { dados: fim } = await api("GET", `/inventarios/${inv.id}`, undefined, token);
    checar("e a contagem continua aberta", fim.status === "ABERTO" && fim.terminos.length === 1, fim.terminos);
    checar("nenhum erro na tela", !est.erros.length && !est.recusas.length, est);
    await ctx.close();
  }

  console.log("5b. registrar perda");
  const perde = await pessoa("perde", ["estoque.perdas", "compras.receber"]);
  {
    const { p, est, ctx } = await abrir(perde, "/tarefas");
    await p.waitForSelector("#tarefas-lista", { timeout: 15000 }).catch(() => {});
    checar("perda e nota abrem as telas simples", await p.evaluate(() =>
      ["perda", "nota"].every((t) => document.querySelector(`[data-tarefa="${t}"]`)
        ?.getAttribute("href") === `/tarefas/${t}`)));
    await tocar(p, '[data-tarefa="perda"]');
    await digitar(p, "#perda-busca", `TEL DOIS ${MARCA}`);
    await tocar(p, `[data-achado="${dois.id}"]`);
    await p.waitForSelector("[data-local]", { timeout: 15000 }).catch(() => {});
    checar("em dois locais, nenhum vem escolhido e o botão diz o que falta", await p.evaluate(() =>
      document.querySelectorAll("[data-local]").length >= 2
      && !document.querySelector('[data-local][aria-pressed="true"]')
      && document.querySelector("#perda-enviar")?.disabled
      && /de onde saiu/i.test(document.querySelector("#perda-enviar").textContent)), await texto(p));
    await tocar(p, `[data-local="${loc.B.id}"]`);
    await digitar(p, 'main input[inputmode="decimal"]', "0,5");
    await tocar(p, "[data-motivo]");
    checar("sem dizer o que aconteceu, não envia",
      await p.$eval("#perda-enviar", (b) => b.disabled));
    await digitar(p, "#perda-obs", "caiu no chão");
    await bemNoCelular(p, "perda");
    await foto(p, "perda");
    await tocar(p, "#perda-enviar");
    await p.waitForSelector("#tarefa-pronto", { timeout: 15000 }).catch(() => {});
    const env = est.enviados[0];
    checar("um envio só, do local que estava na tela", est.enviados.length === 1
      && env?.id_local === loc.B.id && env.quantidade === 0.5 && env.observacao === "caiu no chão", est.enviados);
    await tocar(p, "#tarefa-desfazer");
    checar("e desfaz", await ate(p, () => /Desfeito:/.test(document.body.innerText)));
    checar("nenhum erro na tela", !est.erros.length && !est.recusas.length, est);
    await ctx.close();
  }

  console.log("5c. avisar que chegou uma nota");
  {
    const { p, est, ctx } = await abrir(perde, "/tarefas/nota");
    const registrar = async () => {
      await digitar(p, "#nota-numero", MARCA);
      await tocar(p, "#nota-escrever");
      await digitar(p, "#nota-fornecedor-texto", `Fornecedor ${MARCA}`);
      await tocar(p, "#nota-usar-nome");
      await tocar(p, "#nota-enviar");
    };
    const notas = async () =>
      (await api("GET", `/recebimentos?busca=${MARCA}`, undefined, token)).dados;
    await registrar();
    checar("registra", await ate(p, () => !!document.querySelector("#tarefa-pronto")), await texto(p));
    checar("uma nota só no servidor", (await notas()).length === 1);
    await tocar(p, "#tarefa-pronto button");
    await bemNoCelular(p, "nota");
    await foto(p, "nota");
    await registrar();
    checar("a mesma nota de novo: pergunta, e não grava",
      await ate(p, () => !!document.querySelector("#nota-repetida")) && (await notas()).length === 1, await texto(p));
    await tocar(p, "#nota-mesmo-assim");
    checar("sendo outra entrega, grava", await ate(p, () => !!document.querySelector("#tarefa-pronto"))
      && (await notas()).length === 2);
    for (const r of await notas()) await api("DELETE", `/recebimentos/${r.id}`, undefined, token);
    // O 409 da repetida é esperado; erro de tela, não.
    checar("nenhum erro na tela", !est.erros.length && !est.recusas.length, est);
    await ctx.close();
  }

  console.log("5d. outra loja: enviar pela tela e receber pela tela");
  {
    const filial = await criar("/unidades", { nome: `Filial tela ${MARCA}`, apelido: `F${MARCA}` }, "unidades");
    const daFilial = async (metodo, rota) => (await fetch(API + rota, { method: metodo,
      headers: { Authorization: `Bearer ${token}`, "X-Unidade": String(filial.id) } })).json();
    const la = (await daFilial("GET", "/locais")).find((l) => l.id_unidade === filial.id);
    const la0 = async () => (await daFilial("GET", `/produtos/${dois.id}/locais`))
      .filter((l) => l.id_local === la.id).reduce((s, l) => s + Number(l.quantidade), 0);
    const leva = await pessoa("leva", ["estoque.transferencias", "estoque.transferencia_receber"]);
    const mandar = async (quanto) => {
      const { p, est, ctx } = await abrir(leva, "/tarefas/transferir");
      await tocar(p, `[data-destino="${la.id}"]`);
      await digitar(p, "#transferir-busca", `TEL DOIS ${MARCA}`);
      await tocar(p, `[data-achado="${dois.id}"]`);
      await tocar(p, `#transferir-origem [data-local="${loc.A.id}"]`);
      await digitar(p, `[data-item="${dois.id}"] input`, quanto);
      await tocar(p, "#transferir-conferir");
      await tocar(p, "#transferir-enviar");
      const pronto = await ate(p, () => /Só entra lá/.test(document.querySelector("#tarefa-pronto")?.innerText ?? ""));
      checar(`enviar ${quanto} para outra loja vira remessa`, pronto && est.enviados.length === 1
        && est.enviados[0].itens[0].id_local_origem === loc.A.id && !est.erros.length, await texto(p));
      await ctx.close();
    };
    const receber = async () => {
      const r = await abrir(leva, "/tarefas");
      await r.p.evaluate((u) => localStorage.setItem("botane.unidade", String(u)), filial.id);
      await r.p.goto(`${WEB}/tarefas/receber`, { waitUntil: "networkidle2" });
      await tocar(r.p, "[data-remessa]");
      await r.p.waitForSelector("[data-remessa-item]", { timeout: 15000 }).catch(() => {});
      return r;
    };
    await mandar("2");
    checar("antes de receber, não entrou lá", (await la0()) === 0);
    {
      const { p, est, ctx } = await receber();
      await bemNoCelular(p, "receber");
      await foto(p, "receber");
      await tocar(p, "#receber-tudo");
      checar("“Chegou tudo” faz entrar o que foi enviado",
        await ate(p, () => !!document.querySelector("#tarefa-pronto")) && (await la0()) === 2, await texto(p));
      checar("nenhum erro na tela", !est.erros.length && !est.recusas.length, est);
      await ctx.close();
    }
    await mandar("3");
    {
      const { p, est, ctx } = await receber();
      await tocar(p, "#receber-faltou");
      checar("“Faltou algo” pede quanto chegou", await p.$eval("#receber-enviar", (b) => b.disabled));
      await digitar(p, "[data-remessa-item] input", "9");
      checar("mais do que foi enviado não passa", await p.$eval("#receber-enviar", (b) => b.disabled)
        && /mais do que foi enviado/.test(await texto(p)));
      await digitar(p, "[data-remessa-item] input", "1");
      checar("com falta, pede o motivo", await p.$eval("#receber-enviar", (b) => b.disabled)
        && /Por que faltou/.test(await texto(p)), await texto(p));
      await p.evaluate(() => [...document.querySelectorAll("main section button[aria-pressed]")][0]?.click());
      await esperar(400);
      await tocar(p, "#receber-enviar");
      checar("entra só o que chegou",
        await ate(p, () => !!document.querySelector("#tarefa-pronto")) && (await la0()) === 3, await texto(p));
      checar("nenhum erro na tela", !est.erros.length && !est.recusas.length, est);
      await ctx.close();
    }
  }

  console.log("6. Papéis: a marca da tela simples");
  {
    const { p, ctx } = await abrir(login, "/papeis", { width: 1366, height: 900 });
    // ⚠️ Espera o papel na lista: clicar antes deixa aberto o primeiro, que é de fábrica.
    const achou = await ate(p, (m) => [...document.querySelectorAll("#papeis-lista button")]
      .some((b) => b.textContent.includes(`TEL comum ${m}`)), MARCA);
    checar("o papel está na lista", achou, (await texto(p)).slice(0, 300));
    await p.evaluate((m) => [...document.querySelectorAll("#papeis-lista button")]
      .find((b) => b.textContent.includes(`TEL comum ${m}`))?.click(), MARCA);
    await p.waitForSelector("#papel-tela-simples", { timeout: 15000 }).catch(() => {});
    await esperar(400);
    const marcado = () => p.$eval("#papel-tela-simples", (e) => e.checked).catch(() => null);
    await foto(p, "papeis");
    checar("o papel comum vem desmarcado", (await marcado()) === false, String(await marcado()));
    await p.click("#papel-tela-simples").catch(() => {});
    await p.evaluate(() => [...document.querySelectorAll("main button")]
      .find((b) => b.textContent.trim() === "Salvar")?.click());
    await esperar(1500);
    const { dados: papeis } = await api("GET", "/papeis", undefined, token);
    checar("salvar grava a marca",
      papeis.find((x) => x.nome === `TEL comum ${MARCA}`)?.tela_simples === true);
    await ctx.close();
  }
} finally {
  await navegador.close();
  for (const i of criados.inventarios) await api("DELETE", `/inventarios/${i}`, undefined, token);
  for (const i of criados.pedidos) await api("POST", `/ordens-compra/${i}/cancelar`, {}, token);
  for (const i of criados.agenda) await api("DELETE", `/producao-agenda/${i}`, undefined, token);
  for (const i of criados.usuarios) {
    // ⚠️ Excluir usuário é lógico e prende o papel (409): solta antes.
    await api("PUT", `/usuarios/${i}`, { papeis: [] }, token);
    await api("DELETE", `/usuarios/${i}`, undefined, token);
  }
  for (const i of criados.papeis) await api("DELETE", `/papeis/${i}`, undefined, token);
  for (const i of criados.produtos) await api("DELETE", `/produtos/${i}`, undefined, token);
  for (const i of criados.locais) await api("DELETE", `/locais/${i}`, undefined, token);
  // ⚠️ Duas lojas ativas mudam a barra superior: a filial não pode sobrar ligada.
  for (const i of criados.unidades) await api("PUT", `/unidades/${i}`, { ativo: false }, token);
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
for (const x of falhas) console.log("  -", x);
process.exit(falhas.length ? 1 : 0);
