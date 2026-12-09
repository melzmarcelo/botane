/**
 * O assistente pelo WhatsApp, etapa 1 (migração 151): o número da casa em Integrações ▸
 * Assistente e o vínculo do próprio telefone no Perfil — gerar o código, o webhook ligar,
 * desvincular.
 *
 * 🔑 Pedido do dono (06/11/2026), com o número compartilhado entre as lojas. Estudo em
 * `docs/assistente-whatsapp-estudo.md`. A configuração é fotografada e devolvida no fim (⚠️ a
 * chave secreta, se havia uma, fica a do teste — o roteiro avisa). Tudo em modo simulado.
 *
 *    node scripts/verificar-assistente-whatsapp.mjs     (API na 9200 e o Next na 3100 de pé)
 */
import { createHmac } from "node:crypto";
import puppeteer from "puppeteer-core";

const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const API = "http://127.0.0.1:9200";
const WEB = "http://127.0.0.1:3100";
const MARCA = String(Date.now()).slice(-6);
const PNID = `PNIDTELA${MARCA}`;
const SEGREDO = `segredo-tela-${MARCA}`;
const NUMERO = `(99) 6${MARCA.slice(0, 4)}-${MARCA.slice(2, 6)}`;
const FONE_DONO = `55479${MARCA}33`;
let ok = 0;
const falhas = [];
const checar = (nome, cond, detalhe = "") => {
  if (cond) { ok++; console.log(`  ok   ${nome}`); }
  else { falhas.push(nome); console.log(`  FALHA ${nome} ${typeof detalhe === "string" ? detalhe : JSON.stringify(detalhe)}`); }
};
const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

async function api(metodo, caminho, corpo, token, cabecalhos = {}) {
  const r = await fetch(API + caminho, {
    method: metodo,
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}), ...cabecalhos },
    body: corpo === undefined ? undefined : (typeof corpo === "string" ? corpo : JSON.stringify(corpo)),
  });
  const texto = await r.text();
  try { return { status: r.status, dados: texto ? JSON.parse(texto) : null }; }
  catch { return { status: r.status, dados: texto }; }
}

const { dados: login } = await api("POST", "/auth/login", { email: "admin@botane.com.br", senha: "botane123" });
const token = login.access_token;
const antes = (await api("GET", "/assistente/config", undefined, token)).dados;
const vinculoAntes = (await api("GET", "/assistente/vinculo", undefined, token)).dados;

function webhook(texto) {
  const corpo = JSON.stringify({ entry: [{ changes: [{ value: { metadata: { phone_number_id: PNID },
    messages: [{ from: FONE_DONO, id: `wamid.tela.${MARCA}.${Math.random()}`, type: "text", text: { body: texto } }] } }] }] });
  const assinatura = "sha256=" + createHmac("sha256", SEGREDO).update(corpo).digest("hex");
  return api("POST", "/publico/whatsapp/webhook", corpo, undefined, { "X-Hub-Signature-256": assinatura });
}

async function digitar(p, seletor, valor) {
  await p.$eval(seletor, (el) => { el.value = ""; });
  await p.type(seletor, valor);
}

const navegador = await puppeteer.launch({ executablePath: CHROME, headless: "new", args: ["--no-sandbox"],
                                           defaultViewport: { width: 1280, height: 900 } });
try {
  const p = await navegador.newPage();
  await p.goto(WEB + "/login");
  await p.evaluate((a, r) => { localStorage.setItem("botane.access", a); localStorage.setItem("botane.refresh", r); localStorage.setItem("botane.unidade", "1"); },
                   login.access_token, login.refresh_token);

  console.log("1. Integrações ▸ Assistente: o número da casa");
  await p.goto(`${WEB}/notificacoes?aba=assistente`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#config-assistente", { timeout: 20000 }).catch(() => {});
  checar("a aba Assistente existe em Integrações", !!(await p.$("#config-assistente")));
  checar("mostra o webhook e o token de verificação para colar na Meta",
    await p.evaluate(() => document.querySelector("#config-assistente").textContent.includes("/publico/whatsapp/webhook")));
  if (!(await p.$eval('input[aria-label="ligar o assistente"]', (c) => c.checked)))
    await p.click('input[aria-label="ligar o assistente"]');
  await p.click('[data-modo="simulado"]');
  await digitar(p, 'input[aria-label="número do assistente"]', NUMERO);
  await digitar(p, 'input[aria-label="Phone number ID"]', PNID);
  await digitar(p, 'input[aria-label="chave secreta"]', SEGREDO);
  // 155: o bom dia — ligado, a seção mostra o horário, os dias e o texto do modelo para a Meta.
  if (!(await p.$eval('input[aria-label="ligar o bom dia"]', (c) => c.checked)))
    await p.click('input[aria-label="ligar o bom dia"]');
  await p.waitForSelector('#bomdia-assistente input[aria-label="horário do bom dia"]', { timeout: 5000 }).catch(() => {});
  checar("ligado o bom dia, aparecem horário, dias e o texto do modelo para cadastrar na Meta",
    !!(await p.$('#bomdia-assistente input[aria-label="horário do bom dia"]'))
      && (await p.$$('#bomdia-assistente [data-dia]')).length === 7
      && (await p.$eval("#bomdia-assistente", (d) => d.textContent.includes("{{1}}") && d.textContent.includes("Ver pendências"))));
  // 164: o número pode ser de loja; e os avisos à equipe, com o texto do modelo para a Meta.
  checar("há a escolha de usar um número de loja (vazio = número próprio)",
    (await p.$eval('select[aria-label="número de loja"]', (s) => s.value).catch(() => null)) === "");
  if (!(await p.$eval('#equipe-assistente input[aria-label="ligar Reserva nova pelo site"]', (c) => c.checked)))
    await p.click('#equipe-assistente input[aria-label="ligar Reserva nova pelo site"]');
  await p.waitForSelector('#equipe-assistente input[aria-label="nome do modelo reserva"]', { timeout: 5000 }).catch(() => {});
  checar("ligada a reserva nova, aparecem o nome do modelo e o texto com os botões",
    !!(await p.$('#equipe-assistente input[aria-label="nome do modelo reserva"]'))
      && (await p.$eval('#equipe-assistente [data-aviso="reserva"]', (d) => d.textContent.includes("{{6}}")
        && d.textContent.includes("Confirmar") && d.textContent.includes("Recusar"))));
  await p.$eval("#salvar-assistente", (b) => b.click());
  await esperar(1200);
  const gravado = (await api("GET", "/assistente/config", undefined, token)).dados;
  checar("salvar grava o número ligado, em modo simulado, com a chave secreta",
    gravado.ativa && gravado.modo === "simulado" && gravado.numero === NUMERO && gravado.segredo_configurado, gravado);
  checar("e a reserva nova à equipe, ligada (o pedido novo, não)",
    gravado.equipe?.reserva?.ligado === true && gravado.equipe?.pedido?.ligado === false, gravado.equipe);
  checar("o áudio começa sem serviço de transcrição, sem pedir chave",
    (await p.$eval('#audio-assistente select[aria-label="serviço de transcrição"]', (s) => s.value)) === ""
      && !(await p.$('#audio-assistente input[aria-label="chave da transcrição"]')));
  await p.select('#audio-assistente select[aria-label="serviço de transcrição"]', "groq");
  await p.waitForSelector('#audio-assistente input[aria-label="chave da transcrição"]', { timeout: 5000 }).catch(() => {});
  checar("escolhido o Groq, pede a chave e sugere o modelo dele",
    await p.$eval('#audio-assistente input[aria-label="modelo da transcrição"]', (i) => i.placeholder === "whisper-large-v3-turbo")
      .catch(() => false));
  await p.select('#audio-assistente select[aria-label="serviço de transcrição"]', "");
  checar("a conversa mostra modelo, limite por dia e de onde vem a chave da Anthropic",
    !!(await p.$('#conversa-assistente input[aria-label="modelo"]'))
      && !!(await p.$('#conversa-assistente input[aria-label="limite por dia"]'))
      && (await p.$eval("#conversa-assistente", (d) => d.textContent.includes("Tradução"))));
  checar("a chave secreta volta como “configurada”, nunca o valor",
    await p.$eval('input[aria-label="chave secreta"]', (i) => i.value === "" && i.placeholder.includes("•")));

  console.log("\n2. o Perfil: vincular pelo código");
  await api("DELETE", "/assistente/vinculo", undefined, token);
  await p.goto(`${WEB}/perfil`, { waitUntil: "networkidle2" });
  await p.waitForSelector("#gerar-codigo-assistente", { timeout: 20000 }).catch(() => {});
  checar("o cartão do assistente aparece, sem WhatsApp vinculado",
    await p.evaluate(() => document.querySelector("[data-vinculado]")?.dataset.vinculado === "false"));
  await p.$eval("#gerar-codigo-assistente", (b) => b.click());
  await p.waitForSelector("#codigo-assistente", { timeout: 10000 }).catch(() => {});
  const gerado = await p.evaluate(() => {
    const c = document.querySelector("#codigo-assistente");
    return { mensagem: c?.querySelector(".mono")?.textContent ?? "",
             link: c?.querySelector("a[href*='wa.me']")?.getAttribute("href") ?? "",
             texto: c?.textContent ?? "" };
  });
  const codigo = (gerado.mensagem.match(/BOTANE ([A-Z0-9]{8})/) || [])[1];
  checar("o código aparece com a mensagem pronta", !!codigo, gerado);
  checar("o botão abre o WhatsApp do número da casa com o texto",
    gerado.link.includes(`?text=BOTANE%20${codigo}`) && gerado.texto.includes(NUMERO), gerado);

  const r = await webhook(`BOTANE ${codigo}`);
  checar("o WhatsApp manda o código e o webhook aceita", r.status === 200 && r.dados?.respostas === 1, r);
  await p.evaluate(() => [...document.querySelectorAll("#codigo-assistente button")]
    .find((b) => b.textContent.includes("atualiza"))?.click());
  await p.waitForSelector('[data-vinculado="true"]', { timeout: 10000 }).catch(() => {});
  checar("a tela passa a mostrar o telefone vinculado",
    await p.evaluate(() => document.querySelector('[data-vinculado="true"]')?.textContent.includes("+55 (47)")));
  await p.waitForSelector("#bomdia-perfil", { timeout: 5000 }).catch(() => {});
  checar("vinculado e com o bom dia da casa ligado, o Perfil oferece receber (desmarcado)",
    await p.$eval('#bomdia-perfil input', (c) => !c.checked).catch(() => false));
  await p.click('#bomdia-perfil input');
  await esperar(800);
  checar("marcar liga o bom dia da pessoa",
    (await api("GET", "/assistente/vinculo", undefined, token)).dados?.bom_dia === true);
  // 164: a casa ligou a reserva nova e o admin pode agir — o Perfil oferece; o pedido, não.
  checar("o Perfil oferece a reserva nova (desmarcada) e não o pedido novo, que a casa não ligou",
    await p.$eval('[data-aviso-perfil="reserva"] input', (c) => !c.checked).catch(() => false)
      && !(await p.$('[data-aviso-perfil="pedido"]')));
  await p.click('[data-aviso-perfil="reserva"] input');
  await esperar(800);
  checar("marcar liga a reserva nova da pessoa",
    (await api("GET", "/assistente/vinculo", undefined, token)).dados?.avisos_equipe?.reserva?.ligado === true);

  console.log("\n3. desvincular");
  await p.evaluate(() => [...document.querySelectorAll("#assistente-whatsapp button")]
    .find((b) => b.textContent.trim() === "desvincular")?.click());
  await esperar(200);
  await p.evaluate(() => [...document.querySelectorAll("#assistente-whatsapp button")]
    .find((b) => b.textContent.trim() === "Desvincular")?.click());
  await p.waitForSelector('[data-vinculado="false"]', { timeout: 10000 }).catch(() => {});
  checar("desvincula, com confirmação", !!(await p.$('[data-vinculado="false"]')));
} finally {
  await navegador.close();
  await api("DELETE", "/assistente/vinculo", undefined, token);
  await api("PUT", "/assistente/config", { ativa: antes.ativa, modo: antes.modo, numero: antes.numero,
    phone_number_id: antes.phone_number_id, waba_id: antes.waba_id, api_versao: antes.api_versao,
    token: "", app_secret: "", modelo: antes.modelo, limite_diario: antes.limite_diario,
    transcricao_provedor: antes.transcricao_provedor ?? "", transcricao_modelo: antes.transcricao_modelo ?? "",
    transcricao_chave: "", bom_dia_ligado: antes.bom_dia?.ligado ?? false,
    bom_dia_hora: antes.bom_dia?.hora ?? "07:00", bom_dia_dias: antes.bom_dia?.dias ?? [1, 2, 3, 4, 5, 6],
    bom_dia_so_com_pendencia: antes.bom_dia?.so_com_pendencia ?? true,
    bom_dia_modelo: "", bom_dia_idioma: "",
    id_whatsapp_loja: antes.id_whatsapp_loja ?? null,
    equipe_reserva_ligado: antes.equipe?.reserva?.ligado ?? false, equipe_reserva_modelo: "",
    equipe_pedido_ligado: antes.equipe?.pedido?.ligado ?? false, equipe_pedido_modelo: "",
    equipe_idioma: "" }, token);
  if (antes.segredo_configurado) console.log("  ⚠️ havia chave secreta do assistente: cole a verdadeira de novo em Integrações");
  if (vinculoAntes?.vinculado) console.log("  ⚠️ o admin tinha WhatsApp vinculado antes: vincule de novo em Perfil");
}

console.log(`\n${ok} passaram, ${falhas.length} falharam`);
for (const f of falhas) console.log("  -", f);
process.exit(falhas.length ? 1 : 0);
