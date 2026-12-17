/**
 * 🔑 1.5.09 (17/12/2026, dono: "um salvar por página, no rodapé fixo; validar para ficar compatível com mobile e
 * tablet"). Para cada tela de formulário, em três larguras (celular 390, tablet 820, computador 1366):
 *  - o rodapé de salvar existe e está DENTRO da tela visível (é fixo: tem de aparecer sem rolar);
 *  - o botão Salvar é o que está no ponto do clique (nada — a barra de navegação, a da versão — por cima dele);
 *  - a página não rola de lado;
 *  - há UM salvar visível (botões "Salvar…"/"Gravar…" fora de janelas).
 * Só lê: não clica em salvar, não grava nada.
 *
 * Uso: node scripts/verificar-rodape-salvar.mjs [caminho ...]   (sem argumento, a lista abaixo)
 */
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";
const API = process.env.BOTANE_API ?? "http://127.0.0.1:9200";
const WEB = process.env.BOTANE_WEB ?? "http://127.0.0.1:3100";

// As telas que já seguem o padrão. ⚠️ Tela nova com formulário entra aqui.
export const TELAS = [
  "/empresa",
  "/produtos/1",
  "/fichas/nova",
  "/perfil",
  "/usuarios/1",
  "/usuarios/novo",
  "/fornecedores/novo",
  "/lojas/1",
  "/liberacao",
  "/patrimonio/13",
  "/vales/site",
  "/precificacao/configuracao",
  "/fidelidade/configuracao",
  "/reservas/configuracoes",
  "/reservas/app",
  "/pedidos/novo",
  "/integracoes",
];

const LARGURAS = [
  { nome: "celular", width: 390, height: 844, isMobile: true, hasTouch: true },
  { nome: "tablet", width: 820, height: 1180, isMobile: true, hasTouch: true },
  { nome: "computador", width: 1366, height: 900 },
];

let ok = 0;
const falhas = [];
const checar = (nome, cond, detalhe = "") => {
  if (cond) { ok++; console.log(`  ok   ${nome}`); }
  else { falhas.push(nome); console.log(`  FALHA ${nome} ${typeof detalhe === "string" ? detalhe : JSON.stringify(detalhe)}`); }
};

const r = await fetch(`${API}/auth/login`, {
  method: "POST", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ email: "admin@botane.com.br", senha: "botane123" }),
});
const login = await r.json();

const telas = process.argv.slice(2).length ? process.argv.slice(2) : TELAS;
const navegador = await puppeteer.launch({ executablePath: CHROME, headless: true });
try {
  const p = await navegador.newPage();
  await p.goto(`${WEB}/login`, { timeout: 180000 });
  await p.evaluate((a, rf) => {
    localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", rf); localStorage.setItem("botane.unidade", "1");
  }, login.access_token, login.refresh_token);

  for (const tela of telas) {
    console.log(`\n${tela}`);
    for (const l of LARGURAS) {
      await p.setViewport(l);
      await p.goto(WEB + tela, { waitUntil: "networkidle2", timeout: 180000 });
      await p.waitForSelector(".rodape-salvar", { timeout: 30000 }).catch(() => {});
      await new Promise((ok_) => setTimeout(ok_, 400));
      const m = await p.evaluate(() => {
        const rod = document.querySelector(".rodape-salvar");
        const botao = rod?.querySelector("button.btn-primario");
        const rr = rod?.getBoundingClientRect();
        const rb = botao?.getBoundingClientRect();
        const noPonto = rb ? document.elementFromPoint(rb.left + rb.width / 2, rb.top + rb.height / 2) : null;
        const visivel = (e) => { const b = e.getBoundingClientRect(); return b.width > 0 && b.height > 0 && getComputedStyle(e).visibility !== "hidden"; };
        const salvares = [...document.querySelectorAll("main button")]
          .filter((b) => !b.closest("dialog, [role=dialog]") && visivel(b) && /^(Salvar|Gravar|Criar)/.test(b.textContent.trim()))
          .map((b) => b.textContent.trim());
        return {
          existe: !!rod,
          dentro: !!rr && rr.top >= 0 && rr.bottom <= window.innerHeight,
          livre: !!botao && !!noPonto && (noPonto === botao || botao.contains(noPonto)),
          porCima: noPonto && noPonto !== botao && !botao?.contains(noPonto) ? (noPonto.id || noPonto.className || noPonto.tagName) : null,
          lado: document.documentElement.scrollWidth <= window.innerWidth,
          larguras: [document.documentElement.scrollWidth, window.innerWidth],
          salvares,
        };
      });
      checar(`${l.nome}: o rodapé de salvar aparece sem rolar`, m.existe && m.dentro, m);
      checar(`${l.nome}: nada cobre o botão Salvar`, m.livre, m.porCima);
      checar(`${l.nome}: a página não rola de lado`, m.lado, m.larguras);
      checar(`${l.nome}: um salvar só`, m.salvares.length === 1, m.salvares);
    }
  }
} finally {
  await navegador.close();
}
console.log(`\n${ok} passaram, ${falhas.length} falharam`);
for (const f of falhas) console.log(`  - ${f}`);
process.exit(falhas.length ? 1 : 0);
